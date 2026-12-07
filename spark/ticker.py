"""Starts the draft check (daily.yml) at the right moments, for .github/workflows/ticker.yml.

GitHub's own schedule runs late or not at all, so the ticker job stays running and starts the bot
itself: build_ahead_minutes before each post time (the draft is built, then held until its time and
sent), again a few minutes later in case that start was lost. Standard library only.

    python -m spark.ticker [--minutes 330] [--dry-run]
"""
from __future__ import annotations

import argparse
import subprocess
import sys
import time
import tomllib
from datetime import datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parent.parent
BACKUP_AFTER_MIN = 15


def moments(cfg: dict, start: datetime, end: datetime) -> list[datetime]:
    sch = cfg["schedule"]
    tz = ZoneInfo(sch["timezone"])
    ahead = timedelta(minutes=sch.get("build_ahead_minutes", 40))
    out = set()
    first = start.astimezone(tz).date() - timedelta(days=1)
    for d in range((end - start).days + 3):
        day = first + timedelta(days=d)
        for t in sch["post_times"]:
            h, m = (int(x) for x in t.split(":"))
            at = datetime(day.year, day.month, day.day, h, m, tzinfo=tz).astimezone(timezone.utc)
            for mo in (at - ahead, at - ahead + timedelta(minutes=BACKUP_AFTER_MIN)):
                if mo < at and start <= mo <= end:
                    out.add(mo)
    return sorted(out)


def start_daily() -> None:
    r = subprocess.run(["gh", "workflow", "run", "daily.yml"], capture_output=True, text=True)
    print("started the draft check" if r.returncode == 0 else f"couldn't start it: {r.stderr.strip()}",
          flush=True)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--minutes", type=int, default=330)
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args(argv)
    with open(ROOT / "config.toml", "rb") as f:
        cfg = tomllib.load(f)
    now = datetime.now(timezone.utc)
    plan = moments(cfg, now, now + timedelta(minutes=args.minutes))
    for m in plan:
        print(f"{m:%Y-%m-%d %H:%M} UTC", flush=True)
    if args.dry_run:
        return 0
    for m in plan:
        wait = (m - datetime.now(timezone.utc)).total_seconds()
        if wait > 0:
            time.sleep(wait)
        start_daily()
    return 0


if __name__ == "__main__":
    sys.exit(main())
