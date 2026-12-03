"""Public data sources: Kalshi trades, Polymarket trades, ESPN play-by-play.

None of these need an account or API key. Every timestamp is returned as a
timezone-aware UTC pandas Timestamp so the three feeds sit on one clock.
"""

from __future__ import annotations

import time
from datetime import date

import httpx
import pandas as pd

KALSHI = "https://api.elections.kalshi.com/trade-api/v2"
POLY_GAMMA = "https://gamma-api.polymarket.com"
POLY_DATA = "https://data-api.polymarket.com/v2"
ESPN = "https://site.api.espn.com/apis/site/v2/sports/basketball/nba"

# ESPN abbreviations that differ from the three-letter codes Kalshi and Polymarket share
ESPN_TO_STD = {"GS": "GSW", "NO": "NOP", "NY": "NYK", "SA": "SAS", "UTAH": "UTA", "WSH": "WAS"}

_client = httpx.Client(timeout=30, headers={"User-Agent": "price-discovery-research"})


def _get(url: str, params: dict | None = None) -> dict | list:
    for attempt in range(5):
        r = _client.get(url, params=params)
        if r.status_code == 429 or r.status_code >= 500:
            time.sleep(1.5 * 2**attempt)
            continue
        r.raise_for_status()
        return r.json()
    r.raise_for_status()
    return {}


# ---------------------------------------------------------------- ESPN


def espn_games(day: date) -> pd.DataFrame:
    """NBA games on a US calendar date, with standardized team codes."""
    d = _get(f"{ESPN}/scoreboard", {"dates": day.strftime("%Y%m%d")})
    rows = []
    for e in d.get("events", []):
        comp = e["competitions"][0]
        teams = {c["homeAway"]: c["team"]["abbreviation"] for c in comp["competitors"]}
        rows.append(
            {
                "espn_id": e["id"],
                "date": day,
                "away": ESPN_TO_STD.get(teams["away"], teams["away"]),
                "home": ESPN_TO_STD.get(teams["home"], teams["home"]),
                "start": pd.Timestamp(e["date"]).tz_convert("UTC"),
                "completed": comp["status"]["type"]["completed"],
            }
        )
    return pd.DataFrame(rows)


def espn_plays(espn_id: str) -> pd.DataFrame:
    """Every logged play with its wall-clock time and the running score."""
    d = _get(f"{ESPN}/summary", {"event": espn_id})
    rows = [
        {
            "ts": pd.Timestamp(p["wallclock"]).tz_convert("UTC"),
            "period": p.get("period", {}).get("number"),
            "clock": p.get("clock", {}).get("displayValue"),
            "text": p.get("text", ""),
            "scoring": bool(p.get("scoringPlay")),
            "points": p.get("scoreValue", 0) if p.get("scoringPlay") else 0,
            "away_score": p.get("awayScore"),
            "home_score": p.get("homeScore"),
        }
        for p in d.get("plays", [])
        if p.get("wallclock")
    ]
    return pd.DataFrame(rows).sort_values("ts", kind="stable").reset_index(drop=True)


# ---------------------------------------------------------------- Kalshi


def kalshi_ticker(day: date, away: str, home: str, team: str) -> str:
    """e.g. KXNBAGAME-26NOV16HOUMIA-MIA: the market that pays if `team` wins."""
    return f"KXNBAGAME-{day.strftime('%y%b%d').upper()}{away}{home}-{team}"


def kalshi_trades(ticker: str) -> pd.DataFrame:
    """All trades in one Kalshi market. Price is the YES price in dollars."""
    rows, cursor = [], None
    while True:
        params = {"ticker": ticker, "limit": 1000}
        if cursor:
            params["cursor"] = cursor
        d = _get(f"{KALSHI}/markets/trades", params)
        rows += d.get("trades", [])
        cursor = d.get("cursor")
        if not cursor or not d.get("trades"):
            break
    if not rows:
        return pd.DataFrame(columns=["ts", "price", "size", "taker_side"])
    df = pd.DataFrame(rows)
    return (
        pd.DataFrame(
            {
                "ts": pd.to_datetime(df["created_time"], utc=True, format="ISO8601"),
                "price": df["yes_price_dollars"].astype(float),
                "size": df["count_fp"].astype(float),
                "taker_side": df["taker_side"],
            }
        )
        .sort_values("ts", kind="stable")
        .reset_index(drop=True)
    )


# ---------------------------------------------------------------- Polymarket


def polymarket_moneyline(day: date, away: str, home: str) -> dict | None:
    """The game's moneyline market: condition id and the token id for each team."""
    slug = f"nba-{away.lower()}-{home.lower()}-{day.isoformat()}"
    events = _get(f"{POLY_GAMMA}/events", {"slug": slug})
    if not events:
        return None
    for m in events[0]["markets"]:
        if m.get("sportsMarketType", "moneyline") == "moneyline" and "Spread" not in m["question"] and "O/U" not in m["question"]:
            import json

            outcomes = json.loads(m["outcomes"]) if isinstance(m["outcomes"], str) else m["outcomes"]
            tokens = json.loads(m["clobTokenIds"]) if isinstance(m["clobTokenIds"], str) else m["clobTokenIds"]
            return {"slug": slug, "condition": m["conditionId"], "question": m["question"], "outcomes": dict(zip(outcomes, tokens))}
    return None


def polymarket_trades(condition: str) -> pd.DataFrame:
    """All trades in one Polymarket market (both outcome tokens)."""
    rows, cursor = [], None
    while True:
        params = {"condition": condition, "limit": 500}
        if cursor:
            params["cursor"] = cursor
        d = _get(f"{POLY_DATA}/trades", params)
        rows += d.get("data", [])
        page = d.get("pagination", {})
        cursor = page.get("next_cursor")
        if not page.get("has_more") or not cursor:
            break
    if not rows:
        return pd.DataFrame(columns=["ts", "price", "size", "side", "outcome", "token_id"])
    df = pd.DataFrame(rows)
    return (
        pd.DataFrame(
            {
                "ts": pd.to_datetime(df["timestamp"], unit="s", utc=True),
                "price": df["price"].astype(float),
                "size": df["size"].astype(float),
                "side": df["side"],
                "outcome": df["outcome"],
                "token_id": df["token_id"],
            }
        )
        .sort_values("ts", kind="stable")
        .reset_index(drop=True)
    )
