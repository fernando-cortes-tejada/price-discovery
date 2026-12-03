from datetime import date

import pandas as pd

from price_discovery import event_study as es
from price_discovery.game import Game

T0 = pd.Timestamp("2026-11-17T01:00:00Z")


def ts(sec):
    return T0 + pd.Timedelta(seconds=sec)


def make_game(home_scores=True):
    plays = pd.DataFrame(
        {
            "ts": [ts(0), ts(100), ts(200)],
            "period": [1, 1, 1],
            "clock": ["", "", ""],
            "text": ["start", "makes layup", "makes jumper"],
            "scoring": [False, True, True],
            "points": [0, 2, 2],
            "away_score": [0, 0 if home_scores else 2, 2],
            "home_score": [0, 2 if home_scores else 0, 2],
        }
    )
    # Kalshi jumps 5 cents 2 s after the play; Polymarket 8 s after
    k = pd.DataFrame({"ts": [ts(50), ts(102)], "p_home": [0.50, 0.55 if home_scores else 0.45], "size": 1, "leg": "home"})
    p = pd.DataFrame({"ts": [ts(50), ts(108)], "p_home": [0.50, 0.55 if home_scores else 0.45], "size": 1, "leg": "home"})
    return Game(date(2026, 11, 16), "AAA", "BBB", "", plays, k, p)


def test_asof_uses_last_trade_at_or_before():
    prices = pd.DataFrame({"ts": [ts(10), ts(20)], "p_home": [0.4, 0.6]})
    out = es._asof(prices, pd.DatetimeIndex([ts(5), ts(10), ts(15), ts(25)]))
    assert pd.isna(out[0]) and list(out[1:]) == [0.4, 0.4, 0.6]


def test_isolated_events_and_sign():
    for home_scores, sign in ((True, 1.0), (False, -1.0)):
        ev = es.events(make_game(home_scores))
        assert len(ev) == 2  # 100 s apart, both isolated
        assert ev["sign"].iloc[0] == sign


def test_response_timing():
    r = es.responses(make_game())
    first = r[r["event"] == 0]
    k = first[first["venue"] == "Kalshi"].set_index("tau")["dp"]
    p = first[first["venue"] == "Polymarket"].set_index("tau")["dp"]
    assert k.loc[1] == 0 and round(k.loc[2], 2) == 0.05
    assert p.loc[7] == 0 and round(p.loc[8], 2) == 0.05
    summary, _, _ = es.summarize(r)
    assert summary.loc["Kalshi", "t50_s"] == 2 and summary.loc["Polymarket", "t50_s"] == 8


def test_away_score_moves_home_probability_down_but_counts_positive():
    r = es.responses(make_game(home_scores=False))
    k = r[(r["event"] == 0) & (r["venue"] == "Kalshi")].set_index("tau")["dp"]
    assert round(k.loc[5], 2) == 0.05
