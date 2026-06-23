# CLAUDE.md — arb-observer

Project memory for Claude Code. Read this fully before acting.

## What this is

`arb-observer` is **Phase 1** of a prediction-market arbitrage project: a
**read-only observation harness** for Polymarket ↔ Kalshi. It reads public
market data, prices a depth-aware fill, applies a resolution-mismatch gate, logs
every poll, and reports whether a real, after-fee opportunity exists and how long
it survives. The point of Phase 1 is to learn whether any edge exists *before*
any trading code is written.

Operator is based in Armenia; both venues are accessible there (verified at
build time, but jurisdiction rules change — treat as time-sensitive).

## CRITICAL guardrails (do not violate without an explicit instruction)

1. **This is read-only. Never place, sign, or cancel orders.** Do not add
   authentication, wallet keys, order placement, or any code that can move money
   unless the user explicitly asks to start Phase 2. If asked, confirm first.
2. **Never weaken or bypass the mismatch gate** in `detector.evaluate`
   (`q_estimate < q*`). It is the safeguard that stops a hedge becoming two
   losing bets. Don't auto-match markets by title — pairs are hand-vetted only.
3. **Never commit secrets.** No API keys, private keys, or `.env` contents.
4. **Platform facts are time-sensitive** (fees, endpoints, oracle, jurisdiction,
   API response shapes). When unsure, say so and suggest verifying against live
   docs / `probe.py`; don't invent values.
5. **Definition of done for any change:** `python -m pytest -q` passes (27 tests)
   AND `python run.py --mode sim --duration 6` runs clean. Keep pure functions
   pure and unit-tested.

## Environment

- Windows, Python 3.11, PowerShell. Run commands with `python` (not `python3`).
- Install deps once: `pip install -r requirements.txt`
  (pyyaml, requests; `websockets` only for `--transport ws`).

## How to run

```powershell
python run.py --mode sim                      # offline synthetic books (no network)
python run.py --mode sim --duration 30 --interval 0.5
python run.py --mode live --transport poll    # real public data, REST polling
python run.py --mode live --transport ws      # Polymarket WS + REST backstop
python run.py --stats runs/obs.jsonl          # summarize a saved log
python -m pytest -q                            # test suite (27)
python probe.py kalshi-markets --limit 20 --query fed   # discover Kalshi tickers
python probe.py poly-markets --limit 15                 # discover Polymarket token IDs
python probe.py kalshi-book <TICKER>                    # raw book + parsed asks (verify parser)
python probe.py suggest <KALSHI_TICKER> <POLY_SLUG>     # draft a config pair
```

Live mode needs the machine to reach `api.kalshi.com` and Polymarket endpoints;
it runs a connectivity check first. An empty live log usually means "couldn't
reach / market not found", not "no opportunity" — check the printed diagnostics.

## Architecture (module map)

- `run.py` — CLI; builds feeds per `--mode`/`--transport`; connectivity check;
  resolution re-vet warnings; runs the async observer; prints summary.
- `probe.py` — discovery + parser verification against live public endpoints.
- `config.yaml` — `settings` + the vetted-pair registry. SIM-* pairs are
  synthetic (used only in sim mode). Real pairs start `enabled: false`.
- `arbobs/`
  - `clients/base.py` — `BookSnapshot` (full ask ladders) + `ReadClient`.
  - `clients/kalshi.py` — `parse_orderbook` (handles `orderbook` and
    `orderbook_fp`); YES/NO asks implied by the 1−price duality.
  - `clients/polymarket.py` — `parse_ask_ladder`; market_id is "YES_TOKEN:NO_TOKEN".
  - `clients/simulated.py` — synthetic multi-level books for offline runs.
  - `microstructure.py` — `best_fill` walks both ladders to the
    profit-maximizing size with level-aware fees (depth-aware).
  - `detector.py` — pure `evaluate()`: depth-aware edge + mismatch gate.
  - `registry.py` — `Pair` + validation + `revet_warning()`.
  - `feeds.py` — async transports: `PollingFeed`, `PolymarketWsFeed`
    (WS + REST resync backstop); pure WS parsers. Kalshi WS = Phase 2 (needs auth).
  - `observer.py` — async loop; JSONL logging incl. `leg_skew_s`, `book_age_s`.
  - `stats.py` — "is there an edge?" summary over a log.
  - `fees.py` — simple per-(price, size) fee math (microstructure has the
    level-aware versions used by the detector).
- `tests/` — fees, parsers, microstructure, detector, feeds, registry.

## Key concepts (so suggestions stay correct)

- Price of a binary contract = market-implied probability; YES + NO = $1.
- Arb edge per pair = 1 − (a + b), minus fees/gas/slippage.
- Mismatch gate: adverse mismatch loses ≈ full outlay L; break-even mismatch
  probability `q* = pi_net / (pi_net + L)`. Trade only if `q_estimate < q*`.
- Depth-aware: average fill price worsens as size grows, so opportunities are
  rarer/smaller than top-of-book implies. This is intended honesty, not a bug.
- WS only makes the cache fresher; the REST backstop keeps it correct.

## What NOT to build yet (Phase 2 — explicit request only)

Order placement, Kalshi RSA-PSS request/WS signing, Polymarket EIP-712 order
signing, the executor state machine, RiskManager, kill switch. The design for
these lives in `arbitrage-bot-plan.md` (if present in this folder). The correct
gate before Phase 2 is a log from this harness showing a real, persistent,
mismatch-safe edge.

## Companion docs (if present in this folder)

`arbitrage-bot-plan.md` (full system plan), `prediction-market-arbitrage-course.md`
and `-answer-key.md` (the conceptual background). Prefer these for "why" questions.

## Tone

Be direct and honest about expected value: as a money-maker this is marginal for
retail; as a learning project it is excellent. Don't oversell opportunities.
This is educational tooling, not financial advice.
