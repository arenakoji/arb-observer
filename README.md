# arb-observer

A **read-only research harness** that monitors Polymarket and Kalshi prediction
markets for cross-platform arbitrage opportunities.  It reads public orderbook
data, computes depth-aware fill prices with real fee math, applies a
resolution-mismatch safety gate, and logs whether any genuine after-fee edge
exists and how long it survives.  The goal is to answer the question
empirically — *does a real, persistent, mismatch-safe arb exist?* — before
anyone risks a cent.

> **This is research tooling, not trading software.**  It never places an order,
> holds no API keys, and moves no money.  There is no edge guaranteed — in fact,
> the findings below show the opposite.  Nothing here is financial, legal, or tax
> advice.  All platform facts (fees, endpoints, API shapes) are time-sensitive
> (June 2026) and must be reverified against live docs.

---

## Key Findings

We ran two live-market sweeps during the 2026 FIFA World Cup group stage:

| Sweep | Pairs | Polls | Gross gaps (a+b < 1) | After-fee opportunities |
|---|---|---|---|---|
| Single vetted pair (USA win) | 2 directions | 400 | 0 | **0** |
| Bulk 33-pair screen (8 matches) | 48 directions | 1,249 | 25 (2%) | **0** |

**a+b distribution across all 33 matched pairs:**

```
min    0.9800   (Norway vs France — 2-cent gross gap)
median 0.9900
max    1.0020
```

Gross gaps of 1-2 cents exist but fees (~$2.50-3.00 per 100 contracts) exceed
them every time.  You would need a+b below ~0.97 for fees to be covered.
Full details: [`docs/FINDINGS.md`](docs/FINDINGS.md).

---

## Architecture

```
                  config.yaml (vetted pairs + settings)
                        |
   ┌────────────────────┼───────────────────┐
   │                    v                   │
   │  ┌─────────┐  ┌──────────┐  ┌───────┐ │
   │  │ Kalshi  │  │Polymarket│  │  Sim  │ │   ReadClients
   │  │ Client  │  │  Client  │  │Client │ │   (public, read-only)
   │  └────┬────┘  └────┬─────┘  └───┬───┘ │
   │       └──────┬──────┘            │     │
   │              v                   v     │
   │     ┌──────────────────────────────┐   │
   │     │  Feeds (Poll / WS+backstop) │   │   async cache layer
   │     └──────────────┬───────────────┘   │
   │                    v                   │
   │     ┌──────────────────────────────┐   │
   │     │  Detector (depth-aware edge  │   │   pure evaluate()
   │     │  + mismatch gate)            │   │
   │     └──────────────┬───────────────┘   │
   │                    v                   │
   │     ┌──────────────────────────────┐   │
   │     │  Observer (async loop)       │   │   JSONL logging
   │     │  → Stats (summary)           │   │
   │     └──────────────────────────────┘   │
   └────────────────────────────────────────┘

   discover.py ──── bulk cross-platform matcher + a+b screen
   probe.py   ──── market discovery + parser verification
   run.py     ──── CLI entry point
```

## Module Map

```
arb-observer/
  run.py                  CLI (--mode sim|live, --transport poll|ws, --stats)
  probe.py                discover markets + verify parsers on live data
  discover.py             bulk matcher + top-of-book screen (→ candidates.json)
  config.yaml             settings + vetted-pair registry
  requirements.txt
  arbobs/
    fees.py               simple fee math (per price/size)
    microstructure.py     depth-aware fills + level-aware fees (best_fill)
    detector.py           pure depth-aware evaluate(): edge + mismatch gate
    registry.py           Pair dataclass + validation + re-vet warnings
    feeds.py              PollingFeed, PolymarketWsFeed, WS parsers (async)
    observer.py           async loop + JSONL logging (latency, freshness)
    stats.py              "is there an edge?" summary over a log
    discover.py           matcher + screener (importable)
    clients/
      base.py             BookSnapshot (ask ladders) + ReadClient
      kalshi.py           read-only Kalshi (both orderbook formats)
      polymarket.py       read-only Polymarket CLOB/Gamma
      simulated.py        synthetic multi-level books for offline runs
  tests/                  fees, parsers, microstructure, detector, feeds, registry, discover
  docs/
    FINDINGS.md           full empirical results
```

## Quickstart

```bash
pip install -r requirements.txt   # pyyaml, requests; websockets for --transport ws

# 1. Offline sim — validates the whole pipeline, no network needed
python run.py --mode sim --duration 30 --interval 0.5

# 2. Run tests
python -m pytest -q

# 3. Discover real markets
python probe.py kalshi-markets --limit 20 --query fed
python probe.py poly-markets --limit 15
python probe.py kalshi-book KXFED-26SEP-T4.25     # verify parser on live book

# 4. Bulk cross-platform screen (auto-match + a+b distribution)
python discover.py

# 5. Live observation (REST polling)
python run.py --mode live --transport poll --duration 600 --interval 3

# 6. Live observation (Polymarket WebSocket + REST backstop, fresher)
python run.py --mode live --transport ws --duration 600

# 7. Summarize a saved log
python run.py --stats runs/obs.jsonl
```

## Key Concepts

- **Price of a binary contract** = market-implied probability; YES + NO = $1.
- **Arb edge** per pair = `1 - (a + b)`, minus fees/gas/slippage.
- **Mismatch gate**: adverse resolution mismatch loses the full outlay.
  Break-even mismatch probability `q* = pi_net / (pi_net + L)`.  Trade only if
  `q_estimate < q*`.
- **Depth-aware**: average fill price worsens as size grows, so opportunities
  are rarer/smaller than top-of-book implies.  This is intentional honesty.

## Adding Pairs

Edit `config.yaml`.  Each pair must be a market you have **personally verified
resolves identically** on both venues (same source, cutoff, timezone, edge-case
handling).  Set an honest `q_estimate`.

- Use `probe.py suggest <kalshi_ticker> <poly_slug>` to draft a config entry.
- Start with a **same-platform YES+NO pair** (`q_estimate: 0.0`) for the safest
  test: one resolver, zero mismatch risk.
- Use `discover.py` for bulk auto-matching — but auto-matched pairs are
  **unvetted candidates**, never tradeable until you manually check resolution.

## Phase 1 (this repo) vs Phase 2 (not built)

| | Phase 1 (read-only) | Phase 2 (trading) |
|---|---|---|
| **Status** | Complete, tested | Not started |
| **Gate** | N/A | Log showing real, persistent, mismatch-safe edge |
| **Auth** | None (public endpoints only) | Kalshi RSA-PSS, Polymarket EIP-712 |
| **Orders** | Never | Executor state machine + RiskManager |
| **Code** | This repo | Separate, after Phase 1 proves an edge exists |

The correct gate before Phase 2 is a log from this harness showing a real,
persistent, mismatch-safe edge.  We have not seen one yet.

## License

[MIT](LICENSE)
