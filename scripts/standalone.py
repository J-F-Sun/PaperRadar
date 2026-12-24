"""Console entry point for the downloadable executable."""

import asyncio
import sys
from zoneinfo import ZoneInfo

from paperradar.cli import app, data
from paperradar.ui import Radar


async def smoke_test():
    ZoneInfo("Asia/Shanghai")
    radar = Radar(data(), assisted=False)
    async with radar.run_test(size=(100, 32)) as pilot:
        home = radar.screen
        await pilot.press("u")
        if radar.screen is home:
            raise RuntimeError("Subscription dialog did not open")
        await pilot.press("escape", "q")


if __name__ == "__main__":
    if sys.argv[1:] == ["--smoke-test"]:
        asyncio.run(smoke_test())
    else:
        app(args=sys.argv[1:] or ["tui"])
