"""Smoke test using real validated navigation, without writes."""

import asyncio
import sys

from reader import display, protocol


async def run():
    queue = asyncio.Queue()
    screen = display.Live(queue.put_nowait)
    task = asyncio.create_task(protocol._session(sys.argv[1], None, screen))
    try:
        for i in [0, 2, 5, 6, 8, 9, 13, 14, 15, 5, 19, 21, 25, 26, 29, 32, 5, None]:
            event = await asyncio.wait_for(queue.get(), 45)
            print(
                screen.step,
                event.get("title"),
                event.get("ms"),
                event["state"],
                flush=True,
            )
            assert event["state"] == "page"
            if i is not None:
                assert screen.choose(i, event["revision"])
    finally:
        task.cancel()
        await asyncio.gather(task, return_exceptions=True)


if __name__ == "__main__":
    asyncio.run(run())
