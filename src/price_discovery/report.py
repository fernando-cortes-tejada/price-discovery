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

    fig, ax = plt.subplots(figsize=(8, 4.5))
    for v, c in (("Kalshi", "tab:blue"), ("Polymarket", "tab:orange")):
        ax.plot(norm.index, norm[v], c=c, label=f"{v} (half-way at {summary.loc[v, 't50_s']:.0f} s)")
    ax.axvline(0, c="k", lw=0.8)
    ax.axhline(0.5, c="grey", lw=0.6, ls=":")
    ax.set_xlabel("seconds from ESPN scoring timestamp")
    ax.set_ylabel(f"share of the {es.CLEAN}-second price move")
    ax.set_title(f"Repricing after a basket, {len(games)} NBA games")
    ax.legend()
    fig.tight_layout()
    fig.savefig(out_dir / "response_curves.png", dpi=110)
    summary.to_csv(out_dir / "summary.csv")


if __name__ == "__main__":
    main(*sys.argv[1:2])
