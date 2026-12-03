"""Pool every cached game, estimate each venue's response curve, and bootstrap over games.

usage: uv run python -m price_discovery.report [out_dir]
"""

from __future__ import annotations

import sys
from datetime import date
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from . import event_study as es
from .game import DATA, load


def cached_games():
    for folder in sorted(DATA.iterdir()):
        if not (folder / "espn.parquet").exists():
            continue
        y, m, d, away, home = folder.name.split("-")
        # espn_id is only needed to fetch; everything is already cached
        yield load(date(int(y), int(m), int(d)), away, home, espn_id="")


def main(out: str = "out") -> None:
    out_dir = Path(out)
    out_dir.mkdir(exist_ok=True)
    r = pd.concat([es.responses(g) for g in cached_games()], ignore_index=True)
    summary, curve, norm = es.summarize(r)

    # bootstrap over games: resample whole games, so plays within a game stay together
    rng = np.random.default_rng(0)
    games = r["game"].unique()
    boots = []
    for k in range(500):
        pick = rng.choice(games, size=len(games), replace=True)
        rb = pd.concat([r[r["game"] == g].assign(game=f"{g}#{i}") for i, g in enumerate(pick)])
        s, _, _ = es.summarize(rb)
        boots.append(s["t50_s"].rename(k))
    b = pd.concat(boots, axis=1)
    summary["t50_lo"] = b.quantile(0.05, axis=1)
    summary["t50_hi"] = b.quantile(0.95, axis=1)
    lag = b.loc["Polymarket"] - b.loc["Kalshi"]
    print(f"games: {len(games)}")
    print(summary.round(4).to_string())
    print(f"Polymarket minus Kalshi, t50: {lag.mean():.1f} s (90% CI {lag.quantile(0.05):.1f} to {lag.quantile(0.95):.1f})")

    # per-game half-life: which venue gets half-way first, game by game
    per_game = {}
    for g, rg in r.groupby("game"):
        sg, _, _ = es.summarize(rg)
        if {"Kalshi", "Polymarket"} <= set(sg.index):
            per_game[g] = sg["t50_s"]
    pg = pd.DataFrame(per_game).T.dropna()
    pg["lag_s"] = pg["Polymarket"] - pg["Kalshi"]
    faster = int((pg["lag_s"] > 0).sum())
    print(f"Kalshi half-way first in {faster} of {len(pg)} games; median per-game lag {pg['lag_s'].median():.0f} s")
    pg.to_csv(out_dir / "per_game.csv")

    colors = {"Kalshi": "#2a6fdb", "Polymarket": "#e8833a"}
    fig, (ax, bx) = plt.subplots(1, 2, figsize=(11, 4.2), gridspec_kw={"width_ratios": [1.6, 1]})
    for v, c in colors.items():
        ax.plot(curve.index, 100 * curve[v], c=c, lw=2, label=f"{v} (half-way at {summary.loc[v, 't50_s']:.0f} s)")
    ax.axvline(0, c="k", lw=0.8)
    ax.axhline(0, c="grey", lw=0.5)
    ax.set_xlabel("seconds from ESPN scoring timestamp")
    ax.set_ylabel("price move toward the scoring team (cents)")
    ax.set_title(f"Average repricing after a basket ({int(summary['events'].min()):,} baskets, {len(games)} games)")
    ax.legend(frameon=False)
    bins = np.arange(np.floor(pg["lag_s"].min()) - 0.5, np.ceil(pg["lag_s"].max()) + 1.5)
    bx.hist(pg["lag_s"], bins=bins, color="#888", edgecolor="white")
    bx.axvline(0, c="k", lw=0.8)
    bx.set_xlabel("Polymarket minus Kalshi half-way time (s)")
    bx.set_ylabel("games")
    bx.set_title(f"Kalshi first in {faster} of {len(pg)} games")
    for a in (ax, bx):
        a.spines[["top", "right"]].set_visible(False)
    fig.tight_layout()
    fig.savefig(out_dir / "response_curves.png", dpi=130)
    summary.to_csv(out_dir / "summary.csv")


if __name__ == "__main__":
    main(*sys.argv[1:2])
