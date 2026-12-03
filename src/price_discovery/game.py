"""Assemble one NBA game: the home team's win probability on Kalshi and Polymarket, plus ESPN plays."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from pathlib import Path

import pandas as pd

from . import sources

DATA = Path(__file__).resolve().parents[2] / "data"


@dataclass
class Game:
    day: date
    away: str
    home: str
    espn_id: str
    plays: pd.DataFrame  # ts, period, clock, text, scoring, points, away_score, home_score
    kalshi: pd.DataFrame  # ts, p_home, size, leg ('home' or 'away' market)
    poly: pd.DataFrame  # ts, p_home, size, leg ('home' or 'away' token)

    @property
    def key(self) -> str:
        return f"{self.day.isoformat()}-{self.away}-{self.home}"


def _cached(path: Path, fetch) -> pd.DataFrame:
    if path.exists():
        return pd.read_parquet(path)
    df = fetch()
    path.parent.mkdir(parents=True, exist_ok=True)
    df.to_parquet(path)
    return df


def load(day: date, away: str, home: str, espn_id: str) -> Game:
    """Fetch (or read from cache) everything for one finished game."""
    folder = DATA / f"{day.isoformat()}-{away}-{home}"

    plays = _cached(folder / "espn.parquet", lambda: sources.espn_plays(espn_id))

    def fetch_kalshi() -> pd.DataFrame:
        parts = []
        for team, leg in ((home, "home"), (away, "away")):
            t = sources.kalshi_trades(sources.kalshi_ticker(day, away, home, team))
            if t.empty:
                continue
            # each market pays if its own team wins; express both as P(home wins)
            p = t["price"] if leg == "home" else 1 - t["price"]
            parts.append(pd.DataFrame({"ts": t["ts"], "p_home": p, "size": t["size"], "leg": leg}))
        return pd.concat(parts).sort_values("ts", kind="stable").reset_index(drop=True) if parts else pd.DataFrame(columns=["ts", "p_home", "size", "leg"])

    kalshi = _cached(folder / "kalshi.parquet", fetch_kalshi)

    def fetch_poly() -> pd.DataFrame:
        m = sources.polymarket_moneyline(day, away, home)
        if m is None:
            return pd.DataFrame(columns=["ts", "p_home", "size", "leg"])
        t = sources.polymarket_trades(m["condition"])
        # outcomes are listed away first, home second (slug and title order); checked against final prices in tests
        names = list(m["outcomes"])
        home_token = m["outcomes"][names[1]]
        is_home = t["token_id"] == home_token
        p = t["price"].where(is_home, 1 - t["price"])
        return pd.DataFrame({"ts": t["ts"], "p_home": p, "size": t["size"], "leg": is_home.map({True: "home", False: "away"})}).reset_index(drop=True)

    poly = _cached(folder / "polymarket.parquet", fetch_poly)
    return Game(day, away, home, espn_id, plays, kalshi, poly)


def games_on(day: date) -> pd.DataFrame:
    g = sources.espn_games(day)
    return g[g["completed"]] if not g.empty else g
