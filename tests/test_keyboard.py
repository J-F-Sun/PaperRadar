import asyncio

from paperradar import dialogs
from paperradar.core import library, load
from paperradar.fetch import parse
from paperradar.ui import Radar


def test_keyboard_only_dialogs(tmp_path, monkeypatch):
    monkeypatch.setenv("PAPERRADAR_STATE", str(tmp_path / "state.json"))
    monkeypatch.delenv("PAPERRADAR_DATA", raising=False)
    url = "https://example.org/cfp"
    html = b'<title>Special Issues</title><a href="/cfp/first">First</a><a href="/cfp/second">Second</a>'
    monkeypatch.setattr(dialogs, "fetch", lambda u: parse(u, html))
    opened = []
    monkeypatch.setattr(dialogs.webbrowser, "open", opened.append)
    ui = Radar(load(), assisted=False)
    checks = []
    monkeypatch.setattr(
        ui, "start_sync", lambda force, key: checks.append((force, key))
    )

    async def run():
        async with ui.run_test(size=(80, 24)) as pilot:
            await pilot.press("u")
            first = ui.screen.current()
            await pilot.press("j")
            assert ui.screen.current() != first
            await pilot.press("k", "r", "R", "o", "p")
            assert checks == [(True, first), (True, None)]
            assert opened == [str(ui.screen.sources[first].url)]
            assert first in library().paused
            await pilot.press("p", "escape")
            assert not library().paused
            await pilot.press("a", *url, "ctrl+r")
            await ui.workers.wait_for_complete()
            assert ui.screen.field("name").value == "Special Issues"
            await pilot.press("ctrl+s", "i")
            assert len(library().inbox) == 2
            await pilot.press("o", "y")
            assert opened[-1] == "https://example.org/cfp/first"
            assert len(library().inbox) == 1
            assert any(r.venue.title == "First" for r in load().values())
            await pilot.press("n", "escape")
            assert not library().inbox
            assert not any(r.venue.title == "Second" for r in load().values())
            await pilot.press("H", "e", "p", "n", "y", "r", "ctrl+s")
            assert ui.current().alias == "pnyr"

    asyncio.run(run())
