# Who prices the news first?

How fast does public information reach prediction-market prices, and which venue moves first?

The setting is live NBA games. A basket is public news with a timestamp, so for every scoring
play we can line up the ESPN play-by-play clock against the trades on two prediction markets
that price the same outcome (who wins the game):

- **Kalshi**, a CFTC-regulated exchange: game-winner markets (`KXNBAGAME-…`)
- **Polymarket**: the game's moneyline market

All three feeds are public; no account or API key is needed.

## Method (first pass)

1. **Data.** For each finished game, download every Kalshi and Polymarket trade (timestamped to
   the millisecond and second respectively) and the ESPN play-by-play with wall-clock times.
   Both markets are expressed as P(home team wins).
2. **Events.** Field goals with no other score within 20 seconds either side. Free throws are
   dropped because they are partly predictable from the foul before them.
3. **Response curve.** For each play and venue, the last traded price at offsets from −20 s to
   +60 s around the ESPN timestamp, signed so a move toward the scoring team is positive,
   minus the price at −20 s. Averaged across plays and normalized by the move at +20 s.
4. **Speed.** `t50`: seconds until a venue completes half of its move. Confidence intervals
   come from a bootstrap that resamples whole games.

## Known limitations, and what comes next

- **Last trades, not quotes.** A venue that trades less often looks slower because its last
  trade is stale. Polymarket trades roughly ten times less often than Kalshi in these games.
  Next step: a live recorder for both order books, to measure mid-quote response.
- **ESPN's clock is itself a feed.** Its timestamp is when the play was logged, not when it
  happened, so a market that moves "before" the event is beating ESPN, not the future.
- **One-second resolution** on Polymarket trades and ESPN plays limits how small a lead can be
  measured. With tick data, the Hayashi–Yoshida estimator gives lead–lag without resampling.
- Planned: Hasbrouck information shares between venues, sportsbook odds as a third venue,
  and whether the lag is tradable after Kalshi's fee of 0.07 × p × (1 − p) per contract.

## Usage

```
uv sync
uv run python -m price_discovery.backfill 2026-11-09 2026-11-16   # download games into data/
uv run python -m price_discovery.report out                        # response curves + bootstrap
uv run pytest
```
