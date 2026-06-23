#!/usr/bin/env python3
"""probe.py — discover real markets and verify parsers against live data.

This is your bridge from sim mode to real data. It hits ONLY public, read-only
endpoints (no auth, no funds). Use it to (1) find real market identifiers, and
(2) dump raw order books so you can confirm the parsers read them correctly.

Examples:
  python probe.py kalshi-markets --limit 15 --query fed
  python probe.py poly-markets   --limit 15
  python probe.py kalshi-book    KXFED-26MAR19
  python probe.py poly-book      71321045...        # a token_id
  python probe.py poly-slug      will-the-fed-cut-rates-in-march-2026
  python probe.py suggest        KXFED-26MAR19  <poly-slug>   # draft a config pair
"""
from __future__ import annotations

import argparse
import json
import sys

import requests

from arbobs.clients.kalshi import parse_orderbook
from arbobs.clients.polymarket import parse_ask_ladder

KALSHI = "https://api.elections.kalshi.com/trade-api/v2"
GAMMA = "https://gamma-api.polymarket.com"
CLOB = "https://clob.polymarket.com"
T = 10.0


def _get(url, **kw):
    r = requests.get(url, timeout=T, **kw)
    r.raise_for_status()
    return r.json()


def _clob_token_ids(market: dict):
    """clobTokenIds may arrive as a list or a JSON-encoded string."""
    raw = market.get("clobTokenIds")
    if isinstance(raw, str):
        try:
            raw = json.loads(raw)
        except json.JSONDecodeError:
            return []
    return raw or []


def kalshi_markets(args):
    data = _get(f"{KALSHI}/markets",
                params={"limit": args.limit, "status": "open"})
    markets = data.get("markets", [])
    q = (args.query or "").lower()
    print(f"{'TICKER':<28} {'YES_ASK':>7} {'NO_ASK':>7} {'VOL':>10}  TITLE")
    for m in markets:
        title = (m.get("title") or "")
        if q and q not in title.lower() and q not in m.get("ticker", "").lower():
            continue
        ya = m.get("yes_ask"); na = m.get("no_ask")
        ya = f"{ya/100:.2f}" if isinstance(ya, (int, float)) else "-"
        na = f"{na/100:.2f}" if isinstance(na, (int, float)) else "-"
        print(f"{m.get('ticker',''):<28} {ya:>7} {na:>7} "
              f"{m.get('volume',0):>10}  {title[:50]}")


def poly_markets(args):
    markets = _get(f"{GAMMA}/markets",
                   params={"active": "true", "closed": "false",
                           "limit": args.limit, "order": "volume24hr",
                           "ascending": "false"})
    if isinstance(markets, dict):           # some deployments wrap in a key
        markets = markets.get("data", markets.get("markets", []))
    for m in markets:
        toks = _clob_token_ids(m)
        print(f"\nQ: {m.get('question','')[:80]}")
        print(f"   slug      : {m.get('slug','')}")
        print(f"   vol24h    : {m.get('volume24hr', m.get('volume',''))}")
        print(f"   outcomes  : {m.get('outcomes','')}  prices={m.get('outcomePrices','')}")
        if len(toks) >= 2:
            print(f"   YES token : {toks[0]}")
            print(f"   NO  token : {toks[1]}")
            print(f"   ref       : \"{toks[0]}:{toks[1]}\"   <- paste into config")


def kalshi_book(args):
    payload = _get(f"{KALSHI}/markets/{args.ticker}/orderbook")
    print("--- RAW ---")
    print(json.dumps(payload, indent=2)[:2000])
    yes_asks, no_asks = parse_orderbook(payload)
    ya = yes_asks[0][0] if yes_asks else None
    ysz = yes_asks[0][1] if yes_asks else 0
    na = no_asks[0][0] if no_asks else None
    nsz = no_asks[0][1] if no_asks else 0
    print("\n--- PARSED (what the bot will use) ---")
    print(f"  YES ask ${ya}  size {ysz}   (ladder depth {len(yes_asks)})")
    print(f"  NO  ask ${na}  size {nsz}   (ladder depth {len(no_asks)})")
    if ya is not None and na is not None:
        print(f"  combined a+b = {ya + na:.4f}  (arb only if < 1.00 minus fees)")


def poly_book(args):
    payload = _get(f"{CLOB}/book", params={"token_id": args.token_id})
    print("--- RAW (first 1500 chars) ---")
    print(json.dumps(payload, indent=2)[:1500])
    ladder = parse_ask_ladder(payload)
    print("\n--- PARSED ---")
    print(f"  best ask: {ladder[0] if ladder else None}   (ladder depth {len(ladder)})")


def poly_slug(args):
    m = _get(f"{GAMMA}/markets/slug/{args.slug}", params={"include_tag": "true"})
    if isinstance(m, list) and m:
        m = m[0]
    toks = _clob_token_ids(m)
    print(f"question   : {m.get('question','')}")
    print(f"conditionId: {m.get('conditionId','')}")
    print(f"clobTokenIds: {toks}")
    if len(toks) >= 2:
        print(f"ref        : \"{toks[0]}:{toks[1]}\"")


def suggest(args):
    """Print a ready-to-paste config pair (YES=Polymarket, NO=Kalshi)."""
    m = _get(f"{GAMMA}/markets/slug/{args.poly_slug}")
    if isinstance(m, list) and m:
        m = m[0]
    toks = _clob_token_ids(m)
    if len(toks) < 2:
        print("Could not resolve Polymarket token IDs for that slug.")
        return
    print("# Paste under `pairs:` in config.yaml AFTER verifying both markets\n"
          "# resolve identically (source, cutoff, timezone, edge cases):")
    print(f"""  - pair_id: {args.kalshi_ticker.lower()}-x-{args.poly_slug[:24]}
    yes_venue: polymarket
    yes_ref: "{toks[0]}:{toks[1]}"
    no_venue: kalshi
    no_ref: {args.kalshi_ticker}
    poly_fee_rate: 0.01
    q_estimate: 0.01
    max_pairs_per_trade: 100
    enabled: true
    resolution_notes: "VERIFY resolution match before trusting."
""")


def main(argv=None):
    ap = argparse.ArgumentParser(description="Discover markets / verify parsers (read-only)")
    sub = ap.add_subparsers(dest="cmd", required=True)

    p = sub.add_parser("kalshi-markets"); p.add_argument("--limit", type=int, default=20)
    p.add_argument("--query", default=""); p.set_defaults(fn=kalshi_markets)

    p = sub.add_parser("poly-markets"); p.add_argument("--limit", type=int, default=15)
    p.set_defaults(fn=poly_markets)

    p = sub.add_parser("kalshi-book"); p.add_argument("ticker"); p.set_defaults(fn=kalshi_book)
    p = sub.add_parser("poly-book"); p.add_argument("token_id"); p.set_defaults(fn=poly_book)
    p = sub.add_parser("poly-slug"); p.add_argument("slug"); p.set_defaults(fn=poly_slug)

    p = sub.add_parser("suggest")
    p.add_argument("kalshi_ticker"); p.add_argument("poly_slug")
    p.set_defaults(fn=suggest)

    args = ap.parse_args(argv)
    try:
        args.fn(args)
    except requests.RequestException as e:
        print(f"Network error reaching the exchange: {e}", file=sys.stderr)
        print("Check connectivity to api.elections.kalshi.com / gamma-api.polymarket.com "
              "from your location.", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
