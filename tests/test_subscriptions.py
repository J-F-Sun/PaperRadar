import asyncio
from datetime import date

import pytest
from textual.widgets import Input

from paperradar import dialogs
from paperradar import subscriptions as subs
from paperradar.core import catalog, library, load, save
from paperradar.fetch import parse, public_url
from paperradar.ui import Radar


@pytest.fixture(autouse=True)
def isolated(tmp_path, monkeypatch):
    monkeypatch.setenv("PAPERRADAR_STATE", str(tmp_path / "state.json"))
    monkeypatch.delenv("PAPERRADAR_DATA", raising=False)


def example(url="https://conf.example.org/2028"):
    return parse(
        url,
        b"""<title>TestConf 2028</title>
    <p>Workshop Proposal Deadline: 10 July 2027</p>
    <p>Paper submission: <del>April 5, 2028</del> April 12, 2028</p>
    <p>Paper submission: 2024-03-30</p>
    <p>Abstract deadline: 1 March, 2028</p>
    <p>Camera-ready deadline: 20 June 2028</p>""",
    )


def test_parse():
    p = example()
    assert p.year == 2028
    assert p.dates == {"Regular": date(2028, 4, 12), "Abstract": date(2028, 3, 1)}
    for url in ("file:///tmp/sample", "http://127.0.0.1", "https://[::1]/"):
        with pytest.raises(ValueError):
            public_url(url)


def test_annual(monkeypatch):
    from datetime import datetime

    class Clock:
        year = 2027

        @classmethod
        def now(cls):
            return datetime(cls.year, 2, 1)

    monkeypatch.setattr(subs, "datetime", Clock)

    sources, venues = catalog(library())
    assert len(sources) == 11 and len(venues) == 15
    assert all(v.subscription in sources for v in venues.values())
    save(
        "icc-2027",
        venue=venues["icc-2027"],
        alias="ICC 2027",
        starred=True,
        status="submitted",
    )

    def icc(url):
        year = url.split("icc")[1][:4]
        return parse(
            url,
            f"<title>ICC {year}</title><p>Workshop Paper Submission Deadline: 20 January {year}</p>".encode(),
        )

    monkeypatch.setattr(subs, "fetch", icc)
    subs.update("icc")
    assert load()["icc-2027"].track.deadline == date(2027, 1, 17)
    proposals = library().inbox
    new = next(k for k, v in proposals.items() if v.venue.edition == 2028)
    subs.review(new, True)
    assert load()[new].display_title == "ICC 2028"
    assert not load()[new].personal.starred
    assert load()["icc-2027"].personal.starred
    subs.review("icc-2027", True)
    assert load()["icc-2027"].track.previous == date(2027, 1, 17)
    Clock.year = 2028
    subs.update("icc")
    assert [v.venue.edition for v in library().inbox.values()] == [2029]
    subs.review(next(iter(library().inbox)), True)
    assert "ICC 2029" in {r.display_title for r in load().values()}
    subs.toggle("icc")
    with pytest.raises(ValueError):
        subs.update("icc")
    assert subs.toggle("icc")


def test_feed(monkeypatch):
    url = "https://journal.example.org/cfp"
    page = parse(
        url,
        b'<title>Special Issues</title><a href="/cfp/one">Diffusion</a><a href="/cfp/two">Other</a>',
    )
    key = subs.add(page, "feed", keywords=["diffusion"])
    assert len(library().inbox) == 1
    candidate = next(iter(library().inbox))
    subs.review(candidate, False)
    monkeypatch.setattr(subs, "fetch", lambda _: page)
    subs.update(key)
    assert not library().inbox
    with pytest.raises(ValueError):
        subs.add(page, "feed")


def test_add_tui(monkeypatch):
    monkeypatch.setattr(dialogs, "fetch", example)

    async def scenario():
        ui = Radar(load(), assisted=False)
        async with ui.run_test(size=(104, 36)) as pilot:
            await pilot.press("a")
            ui.screen.query_one("#url", Input).value = "https://conf.example.org/2028"
            await pilot.wait_for_scheduled_animations()
            assert await pilot.click("#fetch")
            # The button message can arrive after an empty worker list is observed.
            async with asyncio.timeout(5):
                while ui.screen.page is None:
                    await pilot.pause()
            assert ui.screen.query_one("#name", Input).value == "TestConf 2028"
            await pilot.wait_for_scheduled_animations()
            assert await pilot.click("#save")
            await pilot.pause()
            assert len(load()) == 20
            await pilot.press("u")
            assert len(ui.screen.keys) == 12
            await pilot.wait_for_scheduled_animations()
            assert await pilot.click("#pause")
            assert library().paused
            await pilot.press("escape", "i")
            assert ui.screen.inbox
            await pilot.press("escape")

    asyncio.run(scenario())


def test_known_feed_and_closed(monkeypatch):
    source = str(load()["tmbmc-agentic-2027"].venue.source)
    url = "https://www.comsoc.org/publications/journals/ieee-tmbmc/cfp"
    page = parse(
        url,
        f"""<title>Call For Papers</title><table>
        <tr><td><a href="{source}">Agentic AI</a></td><td>15 January 2027</td></tr>
        <tr><td><a href="/cfp/archived">Archived</a></td><td>Closed</td></tr>
        <tr><td><a href="/cfp/new">New issue</a></td><td>15 March 2027</td></tr>
        </table>""".encode(),
    )

    def fake_get(u):
        if u == url:
            return page
        raise ValueError("offline")

    monkeypatch.setattr(subs, "fetch", fake_get)
    subs.update("tmbmc")
    inbox = library().inbox
    assert len(inbox) == 2
    assert inbox["tmbmc-agentic-2027"].venue.tracks[0].deadline == date(2027, 1, 15)
    assert {c.venue.tracks[0].deadline for c in inbox.values()} == {
        date(2027, 1, 15),
        date(2027, 3, 15),
    }


def test_journal_and_errors(monkeypatch):
    page = example()
    key = subs.add(page, "journal")
    monkeypatch.setattr(
        subs, "fetch", lambda u: page.model_copy(update={"text": "changed"})
    )
    subs.update(key)
    assert len(library().inbox) == 1

    def offline(url):
        raise ValueError("offline")

    monkeypatch.setattr(subs, "fetch", offline)
    assert "offline" in subs.update(key)[key]
    assert len(library().inbox) == 1


def test_manual_and_cancel(monkeypatch):
    def offline(url):
        raise ValueError("offline")

    monkeypatch.setattr(dialogs, "fetch", offline)

    async def scenario():
        ui = Radar(load(), assisted=False)
        async with ui.run_test(size=(80, 24)) as pilot:
            await pilot.press("a", "escape")
            assert not library().subscriptions
            await pilot.press("a")
            ui.screen.query_one("#url", Input).value = "https://conf.example.org/2028"
            await pilot.press("enter")
            await ui.workers.wait_for_complete()
            ui.screen.query_one("#name", Input).value = "Manual Test 2028"
            ui.screen.query_one("#year", Input).value = "2028"
            await pilot.press("ctrl+s")
            await pilot.pause()
            assert len(load()) == 19

    asyncio.run(scenario())


def test_comsoc_retry(monkeypatch):
    import httpx

    from paperradar import fetch

    calls = []

    def slow(url, connect_timeout):
        calls.append(connect_timeout)
        if len(calls) == 1:
            raise httpx.ConnectTimeout("timed out")
        return parse(
            url,
            b"<title>IEEE WCNC 2027</title><div>Call for Technical Papers Deadline</div><div>15 September 2026</div>",
        )

    monkeypatch.setattr(fetch, "_download", slow)
    page = fetch.fetch(
        "https://www.comsoc.org/conferences-events/ieee-wireless-communications-and-networking-conference-2027"
    )
    assert calls == [25, 30]
    assert page.dates == {"Regular": date(2026, 9, 15)}
    assert page.year == 2027


def test_event_fallback_and_history(monkeypatch):
    def offline(url):
        raise ValueError("连接超时")

    monkeypatch.setattr(dialogs, "fetch", offline)

    async def scenario():
        ui = Radar(load(), assisted=False)
        async with ui.run_test(size=(100, 34)) as pilot:
            await pilot.press("a")
            assert ui.focused.id == "url"
            ui.screen.field(
                "url"
            ).value = "https://www.comsoc.org/conferences-events/ieee-wireless-communications-and-networking-conference-2027"
            await pilot.press("enter")
            await ui.workers.wait_for_complete()
            assert ui.screen.field("name").value.startswith("IEEE Wireless")
            assert ui.screen.field("year").value == "2027"
            assert not ui.screen.field("dates").value
            ui.screen.field("dates").value = "2020-01-01"
            await pilot.press("ctrl+s")
            await pilot.pause()
            assert ui.history and ui.current().venue.title.startswith("IEEE Wireless")

    asyncio.run(scenario())


def test_feed_only_appears_in_manager_until_accepted(monkeypatch):
    url = "https://journal.example.org/cfp"
    page = parse(
        url, b'<title>Special Issues</title><a href="/cfp/new">New molecular issue</a>'
    )
    monkeypatch.setattr(dialogs, "fetch", lambda _: page)

    async def scenario():
        ui = Radar(load(), assisted=False)
        async with ui.run_test(size=(100, 36)) as pilot:
            assert ui.kinds == [None, "conference", "workshop", "si", "journal"]
            await pilot.press("h", "a")
            ui.screen.field("url").value = url
            await pilot.press("enter")
            await ui.workers.wait_for_complete()
            await pilot.pause()
            await pilot.press("ctrl+s")
            await pilot.pause()
            assert all(r.venue.kind != "watchlist" for r in ui.visible_rows)
            key = next(iter(library().subscriptions))
            assert not any(r.venue.subscription == key for r in ui.visible_rows)
            await pilot.press("u")
            assert ui.screen.categories[key] == "feed"
            assert ui.screen.categories["jsac"] == "feed"
            assert ui.screen.categories["icc"] == "workshop"
            assert ui.screen.categories["isit"] == "annual"
            assert ui.screen.categories["jmlr"] == "journal"
            await pilot.press("escape", "i")
            await pilot.click("#approve")
            await pilot.press("escape", "H", "f", "f", "f")
            assert any(
                r.venue.subscription == key and r.venue.kind == "si"
                for r in ui.visible_rows
            )

    asyncio.run(scenario())


def test_workshop_uses_annual_subscription():
    key = subs.add(example(), "workshop", 2028)
    assert library().subscriptions[key].mode == "annual"
    assert {r.venue.kind for r in load().values() if r.venue.subscription == key} == {
        "workshop"
    }
