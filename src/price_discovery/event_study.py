"""Event study: how fast does each venue reprice after a scoring play?

For every ESPN scoring play at wall-clock time t, take each venue's last traded
P(home wins) at t + tau for a grid of offsets tau, and sign it so a move in the
direction of the scoring team is positive. The signed change from the
pre-event level, averaged across plays, traces each venue's response curve.

Prices here are last trades, not quotes. A venue that trades rarely looks slow
because its last trade is stale; the live order-book recorder fixes that later.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from .game import Game

OFFSETS = np.arange(-20, 61, 1)  # seconds around the ESPN timestamp
PRE = -20  # baseline: last price 20 s before the play
CLEAN = 20  # no other scoring play within this many seconds, so [-20, +20] holds one play


def _ns(ts) -> np.ndarray:
    """UTC timestamps as int64 nanoseconds, for fast numpy search."""
    return pd.DatetimeIndex(ts).tz_convert("UTC").tz_localize(None).as_unit("ns").asi8


def _asof(prices: pd.DataFrame, times: pd.DatetimeIndex) -> np.ndarray:
    """Last traded p_home at or before each time (NaN before the first trade)."""
    s = prices.sort_values("ts", kind="stable")
    idx = np.searchsorted(_ns(s["ts"]), _ns(times), side="right") - 1
    out = s["p_home"].to_numpy()[np.clip(idx, 0, None)].astype(float)
    out[idx < 0] = np.nan
    return out


def events(g: Game, min_gap: float = CLEAN) -> pd.DataFrame:
    """Scoring plays isolated by at least `min_gap` seconds from any other scoring play.

    Isolation keeps one play's response window from containing the next play.
    Free throws are dropped: they are partly predictable from the foul before them.
    """
    s = g.plays[g.plays["scoring"]].copy()
    s = s[~s["text"].str.contains("free throw", case=False)]
    allscores = _ns(g.plays.loc[g.plays["scoring"], "ts"]) / 1e9
    keep = []
    for t in _ns(s["ts"]) / 1e9:
        others = allscores[allscores != t]
        keep.append(len(others) == 0 or np.abs(others - t).min() >= min_gap)
    s = s[np.array(keep, dtype=bool)]
    prev_home = g.plays["home_score"].shift()
    s["sign"] = np.where(s["home_score"] > prev_home.loc[s.index], 1.0, -1.0)
    return s[["ts", "period", "points", "sign", "text"]]


def responses(g: Game, venues: dict[str, pd.DataFrame] | None = None) -> pd.DataFrame:
    """Long table: one row per (play, venue, offset) with the signed price change."""
    venues = venues or {"Kalshi": g.kalshi, "Polymarket": g.poly}
    ev = events(g)
    rows = []
    for i, e in enumerate(ev.itertuples()):
        times = pd.DatetimeIndex(e.ts + pd.to_timedelta(OFFSETS, unit="s"))
        for name, prices in venues.items():
            if prices.empty:
                continue
            p = _asof(prices, times)
            base = p[OFFSETS == PRE][0]
            rows.append(
                pd.DataFrame(
                    {
                        "game": g.key,
                        "event": i,
                        "venue": name,
                        "points": e.points,
                        "base": base,
                        "tau": OFFSETS,
                        "dp": e.sign * (p - base),
                    }
                )
            )
    return pd.concat(rows, ignore_index=True) if rows else pd.DataFrame()


def summarize(r: pd.DataFrame, band: tuple[float, float] = (0.1, 0.9)) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    """Mean response curve per venue, normalized by its move at +CLEAN s, and the time to reach 50%.

    Plays whose pre-event probability is outside `band` are dropped: near 0 or 1
    a basket barely moves the price, which only adds noise.
    """
    r = r[(r["base"] >= band[0]) & (r["base"] <= band[1])].dropna(subset=["dp"])
    curve = r.groupby(["venue", "tau"])["dp"].mean().unstack(0)
    norm = curve / curve.loc[CLEAN]
    half = {v: float(norm.index[(norm[v] >= 0.5).to_numpy()].min()) for v in norm}
    n = r.drop_duplicates(["venue", "game", "event"]).groupby("venue").size()
    return pd.DataFrame({"t50_s": half, f"move_{CLEAN}s": curve.loc[CLEAN], "events": n}), curve, norm
