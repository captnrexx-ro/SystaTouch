"""One independent read of the two fault fields. No login, write or retry."""

import asyncio
import sys
from time import monotonic

from reader import worker


async def run(host):
    report = {}
    start = monotonic()
    data = await worker.read_snapshot(host, None, section="faults", report=report)
    print("seconds", round(monotonic() - start, 2))
    print("steps", [s.get("page") for s in report["steps"]])
    print("keys", sorted(data))
    print(
        "complete",
        data.get("complete"),
        data.get("probe_fault"),
        data.get("boiler_fault"),
    )
    return 0 if data.get("complete") else 1


if __name__ == "__main__":
    raise SystemExit(asyncio.run(run(sys.argv[1])))
