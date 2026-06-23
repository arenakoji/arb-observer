# Empirical Findings

Results from running arb-observer against live Polymarket and Kalshi markets
during the 2026 FIFA World Cup group stage (June 2026).

## Summary

**No after-fee, mismatch-gated arbitrage opportunities were found across any
market pair examined.** Gross top-of-book gaps exist (a+b < 1.00) but are
consistently smaller than transaction costs.

## Experiment 1: Single Vetted Pair (Turkiye vs USA)

- **Pair**: "Will USA win?" — identical resolution on both platforms (90 min +
  stoppage time, excludes extra time / penalties)
- **Duration**: 600 seconds, polling every 3 seconds
- **Polls**: 200 per direction (400 total)

| Direction | a+b (every poll) | Net edge |
|---|---|---|
| YES=Poly, NO=Kalshi | 1.0000 (constant) | −$2.66 |
| YES=Kalshi, NO=Poly | 1.0200 (constant) | −$4.65 |

Top-of-book prices did not move once in 10 minutes.  The best direction was
exactly breakeven before fees; after fees, solidly negative.

## Experiment 2: Bulk 33-Pair Screen (World Cup Group Stage)

### Stage 1 — Matching
discover.py auto-matched 33 Kalshi KXWCGAME markets to Polymarket fifwc-*
markets by normalised (date, team pair, outcome).

- Kalshi active markets screened: 84
- Polymarket win/draw markets screened: 70
- Cross-platform matches: 33

### Stage 2 — Top-of-Book a+b Distribution

| Metric | Value |
|---|---|
| Pairs screened | 33 |
| min a+b | **0.9800** |
| median a+b | 0.9900 |
| max a+b | 1.0020 |
| a+b < 1.00 (gross gap) | 18 / 33 (55%) |

The tightest pair was Norway vs France (a+b = 0.98, a 2-cent gross gap).

### Stage 3 — Live Observation (48 config pairs, 10 min)

| Metric | Value |
|---|---|
| Polls | 1,249 |
| Opportunities (after fees + mismatch gate) | **0** |
| Gross gap polls (a+b < 1.00) | 25 / 1,249 (2.0%) |
| Tightest a+b observed | 0.9900 |
| Best net edge | −$0.62 |
| Median net edge | −$2.88 |
| Median leg_skew_s | 11.67 |
| Median book_age_s | 22.55 |

### Why No Opportunities

The tightest pair (Norway vs France, a+b = 0.99) has a 1-cent gross gap per
contract.  Fees on 100 contracts total ~$2.52 (Kalshi quadratic + Polymarket 1%)
plus $0.40 gas = $2.92.  Gross profit at a+b = 0.99 is only $1.00 on 100
contracts, so net = −$1.92.  You would need a+b below ~0.97 for fees to be
covered.

### Would WebSocket Help?

Unlikely to change the result for pre-match books.  Median leg skew was 11.67s
(because 50 pairs shared a 24s poll cycle), so books were stale, but prices
didn't move anyway.  WebSocket transport would matter during a live match when
prices swing on goals — a 22-second-stale book would miss a sub-second
mispricing.  The right test for that scenario is `--transport ws --interval 1`
on a handful of pairs during a live match.

## Interpretation

These results are consistent with the baseline expectation: pure cross-platform
arbitrage on liquid prediction markets is **competed away** at the top-of-book
level.  Market makers on both platforms keep prices aligned to within 1–2 cents
— well inside the fee envelope.

This does not rule out:

- Fleeting in-play opportunities during high-volatility events (goals, breaking
  news) where one platform's book lags.
- Depth-aware opportunities where walking deeper into the book on one side
  creates a brief edge.
- Structural mispricings on less liquid, non-sports markets with fewer
  cross-platform market makers.

The harness is built and tested for all three scenarios.  The honest answer from
Phase 1 is: **no persistent, mismatch-safe edge exists on the markets we tested,
in the conditions we tested.**

---

All platform facts (fees, endpoints, API shapes) are time-sensitive (June 2026).
Educational material, not financial advice.
