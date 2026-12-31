"""One read-only test on an explicitly specified controller. No automatic retry."""

import asyncio
import json
import sys
from datetime import UTC, datetime

from reader import worker


async def run(host):
    report = {}
    try:
        values = await worker.read_snapshot(host, None, report=report)
        report["pressure_bar"] = values.get("pressure")
        report["complete"] = values.get("complete", False)
    finally:
        report["finished"] = datetime.now(UTC).isoformat()
        print(json.dumps(report, indent=2, ensure_ascii=False))
    return 0 if report["complete"] else 1


if __name__ == "__main__":
    raise SystemExit(asyncio.run(run(sys.argv[1])))
