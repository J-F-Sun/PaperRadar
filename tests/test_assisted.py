import asyncio
from datetime import UTC, date, datetime, timedelta
from threading import Event

import pytest
from rich.text import Text
from typer.testing import CliRunner

from paperradar import subscriptions as subs
from paperradar.cli import app
from paperradar.core import catalog, library, load, store_library
from paperradar.fetch import Page
from paperradar.ui import Radar


@pytest.fixture(autouse=True)
def isolated(tmp_path, monkeypatch):
    monkeypatch.setenv("PAPERRADAR_STATE", str(tmp_path / "本地计划.json"))
    monkeypatch.delenv("PAPERRADAR_DATA", raising=False)
    lib = library()
    lib.paused = set(catalog(lib)[0]) - {"icc"}
    store_library(lib)


@pytest.mark.parametrize(
    ("days", "hours"),
    [
        (-8, None),
        (-7, 24),
        (-1, 24),
        (0, 6),
        (7, 6),
        (8, 24),
        (30, 24),
        (31, 72),
        (90, 72),
        (91, 168),
    ],
)
def test_interval(days, hours):
    assert subs.interval(days) == (timedelta(hours=hours) if hours else None)


def test_independent_schedules():
    lib = library()
    sources, venues = catalog(lib)
    now = datetime(2027, 1, 13, tzinfo=UTC)
    sub = sources["icc"]
    stamp = now - timedelta(hours=7)
    lib.attempts["icc"] = {"next": stamp, "item:icc-2027": stamp}
    assert subs.plan(lib, sub, venues, now) == {"item:icc-2027"}
    assert not subs.plan(lib, sub, venues, now + timedelta(days=14))
    assert subs.plan(lib, sub, venues, now + timedelta(days=30)) == {"next"}
    assert subs.plan(lib, sub, venues, now, True) == {"item:icc-2027"}
    assert subs.jobs("icc", True)
    assert len(subs.jobs(force=True)) == 1


def changed(url):
    return Page(
        url=url,
        title="ICC 2027",
        year=2027,
        text="",
        dates={"Workshop": date(2027, 1, 25)},
    )


def test_assisted_and_review(monkeypatch):
    calls = []

    def fake(url):
        calls.append(url)
        return changed(url)

    monkeypatch.setattr(subs, "fetch", fake)

    class FrozenClock:
        @staticmethod
        def now():
            return datetime(2027, 1, 15, 12, tzinfo=UTC)

    monkeypatch.setattr(subs, "datetime", FrozenClock)

    async def wait_for_initial_sync(ui):
        # on_mount schedules start_sync after refresh, before any worker exists.
        refreshed = asyncio.Event()
        ui.call_after_refresh(refreshed.set)
        await asyncio.wait_for(refreshed.wait(), timeout=3)
        await ui.workers.wait_for_complete()

    async def scenario():
        ui = Radar(load())
        async with ui.run_test(size=(80, 24)) as pilot:
            await wait_for_initial_sync(ui)
            assert len(calls) == 1
            assert "待审核 1" in str(ui.bar.content)
            assert load()["icc-2027"].track.deadline == date(2027, 1, 17)
            await pilot.press("i")
            await pilot.click("#approve")
            await pilot.press("escape")
            assert load()["icc-2027"].track.deadline == date(2027, 1, 25)
            assert "待审核 0" in str(ui.bar.content)
        ui = Radar(load())
        async with ui.run_test() as pilot:
            await wait_for_initial_sync(ui)
            assert len(calls) == 1
            await pilot.press("r")
            await ui.workers.wait_for_complete()
            assert len(calls) == 2

    asyncio.run(scenario())


def test_manual_mode_and_retry(monkeypatch):
    def offline(url):
        raise ValueError("网络断开")

    monkeypatch.setattr(subs, "fetch", offline)

    async def scenario():
        ui = Radar(load(), assisted=False)
        async with ui.run_test() as pilot:
            await pilot.pause()
            assert not library().attempts
            await pilot.press("r")
            await ui.workers.wait_for_complete()
            assert "异常 1" in str(ui.bar.content)
            assert "网络断开" in library().checks["icc"]
            assert not subs.jobs()
            assert not library().inbox
            monkeypatch.setattr(subs, "fetch", changed)
            await pilot.press("u")
            ui.screen.query_one("OptionList").highlighted = ui.screen.keys.index("icc")
            await pilot.click("#one")
            await ui.workers.wait_for_complete()
            assert not library().failures["icc"]
            await pilot.press("escape", "r")
            await ui.workers.wait_for_complete()
            assert "异常 0" in str(ui.bar.content)

    asyncio.run(scenario())
    result = CliRunner().invoke(app, ["tui", "--help"])
    assert result.exit_code == 0
    assert "--manual" in Text.from_ansi(result.stdout).plain


def test_exit_while_slow(monkeypatch):
    started = Event()
    release = Event()

    def slow(url):
        started.set()
        release.wait(8)
        return changed(url)

    monkeypatch.setattr(subs, "fetch", slow)

    async def scenario():
        ui = Radar(load())
        async with ui.run_test() as pilot:
            assert await asyncio.to_thread(started.wait, 2)
            assert ui.syncing
            await pilot.press("r", "q")

    try:
        asyncio.run(asyncio.wait_for(scenario(), timeout=4))
        assert not library().attempts
    finally:
        release.set()


def test_review_during_scan(monkeypatch):
    monkeypatch.setattr(subs, "fetch", changed)
    subs.update("icc")
    task = subs.jobs("icc", True)[0]
    result = subs.inspect_source(task)
    subs.review("icc-2027", False)
    subs.apply_result(task, result)
    assert not library().inbox


def test_recheck_changed_candidate(monkeypatch):
    monkeypatch.setattr(subs, "fetch", changed)
    subs.update("icc")
    previous = library().inbox["icc-2027"]
    monkeypatch.setattr(
        subs,
        "fetch",
        lambda url: changed(url).model_copy(
            update={"dates": {"Workshop": date(2027, 1, 30)}}
        ),
    )
    subs.update("icc")
    with pytest.raises(ValueError, match="重新核对"):
        subs.review("icc-2027", True, expected=previous)
    assert load()["icc-2027"].track.deadline == date(2027, 1, 17)


def test_reminder_once(monkeypatch):
    row = load()["icc-2027"]
    row.track.deadline = date.today()
    ui = Radar({row.track.id: row})
    messages = []
    monkeypatch.setattr(
        ui, "notify", lambda message, **kwargs: messages.append(message)
    )
    ui.remind()
    ui.remind()
    assert len(messages) == 1 and "IEEE ICC" in messages[0]
