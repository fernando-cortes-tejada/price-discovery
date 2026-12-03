# Who prices the news first?

How fast does public information reach prediction-market prices, and which venue moves first?

The setting is live NBA games. A basket is public news with a timestamp, so for every scoring
play I line up the ESPN play-by-play clock against the trades on two prediction markets that
price the same outcome (who wins the game):

- **Kalshi**, a CFTC-regulated exchange: game-winner markets (`KXNBAGAME-…`)
- **Polymarket**: the game's moneyline market

All three feeds are public; no account or API key is needed.

## Result

![Average repricing after a basket, and per-game lag](docs/response_curves.png)

59 regular-season games (9–16 Nov 2026), 2.37M Kalshi and 139k Polymarket in-game trades,
about 1,840 isolated baskets.

| | Kalshi | Polymarket |
|---|---|---|
| Seconds to half of the move (t50) | **1 s** | **4 s** |
| Move toward the scoring team after 20 s | 4.5¢ | 4.0¢ |
| Baskets in the study | 1,842 | 1,840 |
| Games where this venue got half-way first | **58 of 59** | 1 of 59 |
| Median gap between trades | 36 ms | 1 s |

Both venues end up pricing a basket about the same (roughly 4–5¢ on a $1 contract when the game
is in play). Kalshi gets half-way about three seconds sooner, and it does so in almost every game:
the median per-game lag is 3 s. Kalshi also starts moving a second or two *before* ESPN's
timestamp, which says more about ESPN's logging delay than about Kalshi.

## Method

1. **Data.** For each finished game, download every Kalshi and Polymarket trade (timestamped to
   the millisecond and second respectively) and the ESPN play-by-play with wall-clock times.
   Both markets are expressed as P(home team wins).
2. **Events.** Field goals with no other score within 20 seconds either side. Free throws are
   dropped because they are partly predictable from the foul before them.
3. **Response curve.** For each play and venue, the last traded price at offsets from −20 s to
   +60 s around the ESPN timestamp, signed so a move toward the scoring team is positive,
   minus the price at −20 s. Plays where the home team's probability is outside 10–90% are
   dropped, since near-decided games barely move. Averaged across plays.
4. **Speed.** `t50`: seconds until a venue completes half of its move at +20 s, pooled and per
   game. A bootstrap that resamples whole games gave a lag of 3 s in every resample; on a
   one-second grid, that means the interval is narrower than the grid.

## What this does not show yet

- **Last trades, not quotes.** A venue that trades less often looks slower because its last
  trade is stale. Polymarket trades far less often than Kalshi in these games, so part of the
  3 s may be that its price is only observed when someone trades. Next step: record both order
  books live and measure the mid-quote response.
- **ESPN's clock is itself a feed.** Its timestamp is when the play was logged, not when it
  happened, so a market that moves "before" the event is beating ESPN, not the future.
- **One-second resolution** on Polymarket trades and ESPN plays limits how small a lead can be
  measured. With tick data, the Hayashi–Yoshida estimator gives lead–lag without resampling.
- **Is the move the right size?** A win-probability model (score difference as a random walk
  over the time left) says how much each basket should move the price, which tests over- or
  under-reaction rather than only speed.
- **Is the lag tradable?** Not tested. Kalshi's taker fee is 0.07 × p × (1 − p) per contract,
  close to 2¢ near even odds, which is a large share of a 4¢ move.

## Usage

```
uv sync
uv run python -m price_discovery.backfill 2026-11-09 2026-11-16   # download games into data/
uv run python -m price_discovery.report out                        # curves, bootstrap, per-game lags
uv run pytest
```

Code layout: `sources.py` (API clients), `game.py` (one game's aligned data, cached as parquet),
`event_study.py` (event selection and response curves), `report.py` (pooling, bootstrap, figure).
