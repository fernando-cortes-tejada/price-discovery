"""Download every finished NBA game in a date range into data/ (cached per game).

usage: uv run python -m price_discovery.backfill 2026-11-10 2026-11-16
"""

from __future__ import annotations

import sys
from datetime import date, timedelta

from .game import games_on, load


def main(start: str, end: str) -> None:
    d, last = date.fromisoformat(start), date.fromisoformat(end)
    while d <= last:
        for r in games_on(d).itertuples():
            try:
                g = load(d, r.away, r.home, r.espn_id)
                print(f"{g.key}: plays={len(g.plays)} kalshi={len(g.kalshi)} poly={len(g.poly)}", flush=True)
            except Exception as e:  # keep going; one bad game should not stop the backfill
                print(f"{d} {r.away}@{r.home}: FAILED {e!r}", flush=True)
        d += timedelta(days=1)


if __name__ == "__main__":
    main(*sys.argv[1:3])
