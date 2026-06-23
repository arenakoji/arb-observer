#!/usr/bin/env python3
"""arb-observer — Phase 1 read-only observation harness (async, multi-transport).

  python run.py --mode sim                       # offline synthetic books
  python run.py --mode live --transport poll     # REST polling (default)
  python run.py --mode live --transport ws       # Polymarket WebSocket + REST backstop
  python run.py --stats runs/obs.jsonl           # summarize a saved log

Never places an order. Reads public market data, prices a depth-aware fill,
applies the mismatch gate, logs latency + freshness, and reports whether any
real opportunity existed.
"""
from __future__ import annotations

import argparse
import asyncio
import os
import sys
from collections import defaultdict

import requests
import yaml

from arbobs.clients import KalshiReadClient, PolymarketReadClient, make_sim_pair
from arbobs.feeds import PollingFeed, PolymarketWsFeed
from arbobs.observer import AsyncObserver
from arbobs.registry import load_pairs
from arbobs.stats import print_report, summarize


def venue_markets(pairs):
    m = defaultdict(set)
    for p in pairs:
        m[p.yes_venue].add(p.yes_ref)
        m[p.no_venue].add(p.no_ref)
    return {v: sorted(s) for v, s in m.items()}


def connectivity_check(venues) -> None:
    probes = {
        "kalshi": ("https://api.elections.kalshi.com/trade-api/v2/markets", {"limit": 1}),
        "polymarket": ("https://clob.polymarket.com/ok", None),
    }
    print("Connectivity:")
    for v in venues:
        url, params = probes.get(v, (None, None))
        if not url:
            continue
        try:
            r = requests.get(url, params=params, timeout=6)
            print(f"  {v:<11} reachable (HTTP {r.status_code})")
        except requests.RequestException as e:
            print(f"  {v:<11} UNREACHABLE -- {type(e).__name__}. "
                  f"Check access from your location.")


def build_feeds(mode, transport, pairs, interval):
    vmarkets = venue_markets(pairs)
    if mode == "sim":
        sim = make_sim_pair(seed=42)
        return {v: PollingFeed(sim[v], ids, interval) for v, ids in vmarkets.items()}

    feeds = {}
    if "polymarket" in vmarkets:
        if transport == "ws":
            feeds["polymarket"] = PolymarketWsFeed(vmarkets["polymarket"],
                                                   resync_s=max(2.0, interval))
        else:
            feeds["polymarket"] = PollingFeed(PolymarketReadClient(),
                                              vmarkets["polymarket"], interval)
    if "kalshi" in vmarkets:
        if transport == "ws":
            print("Note: Kalshi WebSocket needs authentication (Phase 2); "
                  "using REST polling for Kalshi this run.")
        feeds["kalshi"] = PollingFeed(KalshiReadClient(), vmarkets["kalshi"], interval)
    return feeds


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Prediction-market arb observer (read-only)")
    ap.add_argument("--mode", choices=["sim", "live"], default="sim")
    ap.add_argument("--transport", choices=["poll", "ws"], default="poll")
    ap.add_argument("--config", default="config.yaml")
    ap.add_argument("--out", default="runs/obs.jsonl")
    ap.add_argument("--duration", type=float, default=None)
    ap.add_argument("--interval", type=float, default=None)
    ap.add_argument("--eval-interval", type=float, default=None)
    ap.add_argument("--stats", default=None)
    args = ap.parse_args(argv)

    if args.stats:
        print_report(summarize(args.stats))
        return 0

    with open(args.config) as fh:
        cfg = yaml.safe_load(fh)
    settings = cfg.get("settings", {})
    pairs = load_pairs(cfg.get("pairs", []))

    if args.mode == "sim":
        pairs = [p for p in pairs if p.pair_id.startswith("SIM")]
    else:
        pairs = [p for p in pairs if not p.pair_id.startswith("SIM")]
        if not any(p.enabled for p in pairs):
            print("No real pairs enabled for live mode.\n"
                  "  1. python probe.py poly-markets   and  python probe.py kalshi-markets\n"
                  "  2. Edit config.yaml: set a pair's refs to real IDs and enabled: true\n"
                  "     (start with a same-platform Kalshi YES+NO pair: q_estimate 0.0).\n"
                  "  3. python probe.py kalshi-book <TICKER> verifies the parser, then re-run.")
            return 0

    enabled = [p for p in pairs if p.enabled]
    # resolution re-vet warnings (improvement #7)
    warnings = [w for w in (p.revet_warning() for p in enabled) if w]
    if warnings:
        print("Resolution vetting warnings:")
        for w in warnings:
            print(f"  ! {w}")

    interval = args.interval if args.interval is not None else settings.get("interval", 1.5)
    duration = args.duration if args.duration is not None else settings.get("duration", 30)
    if args.eval_interval is not None:
        eval_interval = args.eval_interval
    else:
        eval_interval = 0.25 if args.transport == "ws" else interval

    if args.mode == "live":
        connectivity_check(venue_markets(enabled).keys())

    os.makedirs(os.path.dirname(args.out) or ".", exist_ok=True)
    feeds = build_feeds(args.mode, args.transport, enabled, interval)
    obs = AsyncObserver(feeds, enabled, args.out,
                        gas=settings.get("gas", 0.40),
                        buffer=settings.get("buffer", 0.005))
    asyncio.run(obs.run(duration=duration, eval_interval=eval_interval))

    print("\n--- SUMMARY ---")
    print_report(summarize(args.out))
    return 0


if __name__ == "__main__":
    sys.exit(main())
