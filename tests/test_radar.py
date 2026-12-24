import asyncio
import json
from datetime import UTC, date, datetime
from zoneinfo import ZoneInfo

import pytest
from textual.widgets import Input, Select
from typer.testing import CliRunner

from paperradar.cli import app
from paperradar.core import Track, load, save, select
from paperradar.ui import Radar


@pytest.fixture(autouse=True)
def isolated(tmp_path, monkeypatch):
    monkeypatch.setenv("PAPERRADAR_STATE", str(tmp_path / "test.json"))
    monkeypatch.delenv("PAPERRADAR_DATA", raising=False)


now = datetime(2026, 12, 24, 12, tzinfo=UTC)


def test_migration():
    rows = load()
    assert len(rows) == 18
    assert len({r.venue.source for r in rows.values()}) == 15
    assert sum(bool(r.day()) for r in rows.values()) == 14
    assert len(select(rows, now, kind="si")) == 5
    assert len(select(rows, now, days=30)) == 5
    assert select(rows, now, days=7)[0].track.id == "tmbmc-agentic-2027"
    assert not rows["globecom-2027"].day()
    assert not rows["molcom-letter-2027"].local()


def test_aoe():
    row = load()["isit-2027"]
    assert (
        row.track.instant().astimezone(ZoneInfo("Asia/Shanghai")).isoformat()
        == "2027-01-16T19:59:00+08:00"
    )
    assert row.left(datetime(2027, 1, 16, 11, 58, tzinfo=UTC)) == "0d 00h 01m"
    assert row.left(datetime(2027, 1, 16, 12, tzinfo=UTC)) == "已过"


@pytest.mark.parametrize(
    "fields",
    [
        {"verification": "estimated", "deadline": "2027-02-03"},
        {"verification": "confirmed", "deadline": "2027-02-30"},
        {"verification": "extended", "deadline": "2027-01-01"},
        {"verification": "confirmed", "deadline": "2027-01-01", "clock": "23:59"},
        {
            "verification": "confirmed",
            "deadline": "2027-01-01",
            "clock": "23:59",
            "zone": "Invalid/Zone",
        },
    ],
)
def test_validation(fields):
    with pytest.raises(ValueError):
        Track(id="demo", name="Test", **fields)


def test_cli():
    run = CliRunner()
    assert run.invoke(app, ["check"]).exit_code == 0
    key = "molcom-letter-2027"
    assert (
        run.invoke(
            app, ["set", key, "--star", "--goal", "2027-01-01", "--status", "writing"]
        ).exit_code
        == 0
    )
    assert run.invoke(app, ["set", key, "--goal", "oops"]).exit_code != 0
    result = run.invoke(
        app, ["list", "--json", "--all", "--starred", "--type", "workshop"]
    )
    assert [x["id"] for x in json.loads(result.stdout)] == [key]
    save(key, status="submitted")
    assert load()[key].personal.goal == date(2027, 1, 1)
    assert [r.track.id for r in select(load(), now, query="molcom-")] == [
        "molcom-abstract-2027"
    ]
    assert run.invoke(app, ["set", key, "--goal", "-", "--no-star"]).exit_code == 0
    assert load()[key].personal.goal is None


def test_tui():
    async def scenario():
        ui = Radar(load(), assisted=False)
        async with ui.run_test(size=(110, 32)) as pilot:
            await pilot.press("h")
            assert ui.history
            await pilot.press("h")
            assert not ui.history
            await pilot.press("h", "/", "i", "s", "i", "t", "enter", "s")
            assert ui.current().track.id == "isit-2027"
            assert load()["isit-2027"].personal.starred
            await pilot.press("e")
            ui.screen.query_one(Select).value = "writing"
            ui.screen.query_one("#goal", Input).value = "2027-01-05"
            await pilot.click("Button")
            await pilot.pause()
            assert load()["isit-2027"].personal.status == "writing"
            await pilot.press("escape", "b")
            assert len(ui.visible_rows) == 1
            await pilot.resize_terminal(78, 24)
            assert ui.screen.has_class("compact")
            await pilot.press("s")
            assert ui.current() is None
            await pilot.press("b", "j", "k", "f")
            assert ui.current().venue.kind == "conference"

    asyncio.run(scenario())


def test_conflict():
    paper = load()["nano-paper-2027"].track
    assert paper.verification == "conflict"
    assert paper.deadline == date(2027, 2, 20)
    assert "3 月 5 日" in paper.hint


def test_duplicate_id(tmp_path, monkeypatch):
    import yaml

    venue = load()["isit-2027"].venue.model_dump(mode="json")
    (tmp_path / "test.yml").write_text(yaml.safe_dump([venue, venue]))
    monkeypatch.setenv("PAPERRADAR_DATA", str(tmp_path))
    with pytest.raises(ValueError, match="重复 ID"):
        load()


def test_wrapped_title_alignment():
    async def scenario():
        row = load()["tmbmc-agentic-2027"]
        ui = Radar({row.track.id: row}, assisted=False)
        ui.history = True
        async with ui.run_test(size=(110, 32)) as pilot:
            for width, marker in [(110, "  "), (78, "★ ")]:
                if marker.strip():
                    await pilot.press("s")
                    await pilot.resize_terminal(width, 32)
                await pilot.pause()
                lines = [ui.items.render_line(i).text.rstrip() for i in range(6)]
                end = next(i for i, line in enumerate(lines) if "Manuscript" in line)
                assert end >= 2
                assert lines[0][:2] == marker
                assert all(line.startswith("  ") for line in lines[1 : end + 1])
                assert " ".join(line[2:] for line in lines[:end]) == row.venue.title

    asyncio.run(scenario())


def test_alias_scope_and_search():
    rows = load()
    for key, alias in [
        ("jmlr", "ML Journal"),
        ("tmbmc-molcomplex-2027", "复杂扩散"),
        ("molcom-letter-2027", "MCW"),
    ]:
        save(key, venue=rows[key].venue, alias=alias)
    updated = load()
    assert updated["jmlr"].display_title == "ML Journal"
    assert updated["tmbmc-molcomplex-2027"].display_title == "复杂扩散"
    assert not updated["tmbmc-agentic-2027"].alias
    assert updated["molcom-abstract-2027"].display_title == "MCW 2027"
    for term in ("mcw 2027", "MolCom 2027"):
        assert len(select(updated, now, query=term)) == 2
    assert "MolCom 2027" in updated["molcom-letter-2027"].details(now)


def test_alias_editor():
    async def scenario():
        ui = Radar(load(), assisted=False)
        async with ui.run_test(size=(80, 24)) as pilot:
            await pilot.press("h", "/", "i", "s", "i", "t", "enter", "e")
            assert ui.focused.id == "alias"
            ui.screen.query_one("#alias", Input).value = "InfoTheory"
            await pilot.press("ctrl+s")
            await pilot.pause()
            assert ui.current().display_title == "InfoTheory 2027"
            assert "InfoTheory 2027" in ui.items.render_line(0).text
            await pilot.press("e")
            assert ui.screen.query_one("#alias", Input).value == "InfoTheory"
            ui.screen.query_one("#alias", Input).value = ""
            await pilot.press("ctrl+s")
            await pilot.pause()
            assert load()["isit-2027"].display_title == "IEEE ISIT 2027"

    asyncio.run(scenario())


def test_footer_shortcuts_and_home():
    from paperradar.ui import Shortcuts

    async def scenario():
        ui = Radar(load(), assisted=False)
        async with ui.run_test(size=(80, 24)) as pilot:
            # The footer mounts its key labels after the first bindings refresh.
            async with asyncio.timeout(3):
                while True:
                    await pilot.pause()
                    footer = ui.screen._compositor.render_strips()[-1].text
                    if footer.strip():
                        break
            assert (
                footer.split() == "/ 搜索 f 类型 s 收藏 o 官网 q 退出 ? 快捷键".split()
            )
            await pilot.press("F")
            assert ui.kinds[ui.kind_index] == "journal"
            await pilot.press("f", "h", "b", "f", "/", "i", "s", "i", "t", "enter", "?")
            assert isinstance(ui.screen, Shortcuts)
            await pilot.press("escape")
            assert ui.history and ui.starred and ui.kind_index == 1
            await pilot.press("H")
            assert not ui.history and not ui.starred and ui.kind_index == 0
            assert ui.query_one(Input).value == ""
            assert ui.visible_rows == select(ui.rows, datetime.now().astimezone())
            assert ui.items.highlighted == 0

    asyncio.run(scenario())


@pytest.mark.parametrize(
    ("key", "labels"),
    [
        ("isit-2027", ["原时区", "本地"]),
        ("nano-paper-2027", ["截稿日"]),
        ("jmlr", []),
    ],
)
def test_current_deadline_highlight(key, labels):
    async def scenario():
        ui = Radar({key: load()[key]}, assisted=False)
        ui.history = True
        async with ui.run_test(size=(80, 24)) as pilot:
            await pilot.pause()
            text = ui.query_one("#detail").content
            highlighted = [
                text.plain[s.start : s.end]
                for s in text.spans
                if s.style == "bold #ff6666"
            ]
            assert [line.split()[0] for line in highlighted] == labels

    asyncio.run(scenario())
