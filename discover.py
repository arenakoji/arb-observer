#!/usr/bin/env python3
"""discover.py — cross-platform matcher + bulk top-of-book screen.

Stage 1: match Kalshi KXWCGAME markets to Polymarket fifwc-* markets by
         (date, team pair, outcome).  Save to candidates.json.
Stage 2: bulk a+b screen using top-of-book prices from both platforms.
         Report distribution; list the 10 tightest pairs.
Stage 3: write promising pairs (a+b < 1.01) to config.yaml for live observation.

All read-only.  Auto-matched pairs are UNVETTED candidates — never trade
without manually verifying resolution rules.
"""
from __future__ import annotations

import json
import sys
import time
from typing import Dict, List

import requests

from arbobs.discover import (
    canon_team as _canon,
    parse_kalshi_ticker as _parse_kalshi_ticker,
    parse_poly_slug as _parse_poly_slug,
    match_key as _match_key,
)

# ---------------------------------------------------------------------------
# API endpoints
# ---------------------------------------------------------------------------
KALSHI = "https://api.elections.kalshi.com/trade-api/v2"
GAMMA = "https://gamma-api.polymarket.com"
CLOB = "https://clob.polymarket.com"
T = 12.0  # request timeout

sess = requests.Session()


def _get(url, **kw):
    r = sess.get(url, timeout=T, **kw)
    r.raise_for_status()
    return r.json()


# ---------------------------------------------------------------------------
# Stage 1 — pull and match
# ---------------------------------------------------------------------------

def _fetch_kalshi_wc() -> List[dict]:
    """Fetch all active KXWCGAME markets (paginated)."""
    markets: list = []
    cursor = ""
    while True:
        params: dict = {"limit": 200, "series_ticker": "KXWCGAME"}
        if cursor:
            params["cursor"] = cursor
        d = _get(f"{KALSHI}/markets", params=params)
        batch = d.get("markets", [])
        markets.extend(m for m in batch if m.get("status") == "active")
        cursor = d.get("cursor", "")
        if not cursor or not batch:
            break
        time.sleep(0.15)
    return markets


def _fetch_poly_wc() -> List[dict]:
    """Fetch Polymarket fifwc-* game events with their markets."""
    all_events: list = []
    for offset in range(0, 300, 100):
        data = _get(
            f"{GAMMA}/events",
            params={
                "limit": 100, "offset": offset,
                "active": "true", "closed": "false",
                "order": "volume24hr", "ascending": "false",
            },
        )
        if isinstance(data, dict):
            data = data.get("data", data.get("events", []))
        wc = [e for e in data if (e.get("slug") or "").startswith("fifwc-")]
        all_events.extend(wc)
        if len(data) < 100:
            break
        time.sleep(0.15)
    return all_events


def stage1() -> List[dict]:
    """Pull both platforms, match, save candidates.json, return list."""
    print("--- STAGE 1: fetch + match ---")

    # Kalshi
    print("  Fetching Kalshi KXWCGAME markets...")
    k_markets = _fetch_kalshi_wc()
    print(f"  Kalshi active markets: {len(k_markets)}")

    k_by_key: Dict[str, dict] = {}
    for m in k_markets:
        parsed = _parse_kalshi_ticker(m["ticker"])
        if not parsed:
            continue
        date, t1, t2, out = parsed
        key = _match_key(date, t1, t2, out)
        k_by_key[key] = {
            "ticker": m["ticker"],
            "yes_ask": float(m.get("yes_ask_dollars") or 0),
            "no_ask": float(m.get("no_ask_dollars") or 0),
            "yes_bid": float(m.get("yes_bid_dollars") or 0),
            "no_bid": float(m.get("no_bid_dollars") or 0),
            "volume": float(m.get("volume_fp") or 0),
            "date": date,
            "team_a": t1,
            "team_b": t2,
            "outcome": out,
        }

    # Polymarket
    print("  Fetching Polymarket fifwc-* events...")
    p_events = _fetch_poly_wc()
    p_win_markets: list = []
    for evt in p_events:
        for mkt in evt.get("markets") or []:
            slug = mkt.get("slug") or ""
            parsed = _parse_poly_slug(slug)
            if not parsed:
                continue
            # only "win" and "draw" markets (skip spreads, O/U, props)
            q = (mkt.get("question") or "").lower()
            if "win" not in q and "draw" not in q:
                continue
            p_win_markets.append((parsed, mkt))

    print(f"  Polymarket win/draw markets: {len(p_win_markets)}")

    p_by_key: Dict[str, dict] = {}
    for (date, t1, t2, out), mkt in p_win_markets:
        key = _match_key(date, t1, t2, out)
        toks = mkt.get("clobTokenIds", [])
        if isinstance(toks, str):
            toks = json.loads(toks)
        if len(toks) < 2:
            continue
        prices = mkt.get("outcomePrices", "")
        if isinstance(prices, str):
            try:
                prices = json.loads(prices)
            except (json.JSONDecodeError, TypeError):
                prices = []
        p_by_key[key] = {
            "slug": mkt.get("slug", ""),
            "yes_token": toks[0],
            "no_token": toks[1],
            "mid_yes": float(prices[0]) if prices else 0,
            "mid_no": float(prices[1]) if len(prices) > 1 else 0,
            "date": date,
            "team_a": t1,
            "team_b": t2,
            "outcome": out,
        }

    # Match
    matched = []
    for key in sorted(set(k_by_key) & set(p_by_key)):
        k = k_by_key[key]
        p = p_by_key[key]
        matched.append({
            "key": key,
            "kalshi": k,
            "poly": p,
        })

    print(f"\n  Matched pairs: {len(matched)}")
    for c in matched[:10]:
        k, p = c["kalshi"], c["poly"]
        print(f"    {k['ticker']:45s} <-> {p['slug'][:50]}")

    with open("candidates.json", "w") as f:
        json.dump(matched, f, indent=2)
    print(f"  Saved {len(matched)} candidates to candidates.json")
    return matched


# ---------------------------------------------------------------------------
# Stage 2 — bulk top-of-book screen
# ---------------------------------------------------------------------------

def _batch_poly_prices(token_ids: List[str], side: str = "BUY",
                       batch_size: int = 50) -> Dict[str, float]:
    """Fetch Polymarket CLOB prices in batches via POST /prices.
    side='BUY' = best ask (price to buy YES/NO token).
    """
    prices: Dict[str, float] = {}
    for i in range(0, len(token_ids), batch_size):
        chunk = token_ids[i:i + batch_size]
        # POST body: list of {token_id, side}
        body = [{"token_id": t, "side": "sell"} for t in chunk]  # sell side gives us bid
        body += [{"token_id": t, "side": "buy"} for t in chunk]  # buy side gives us ask
        try:
            r = sess.post(f"{CLOB}/prices", json=body, timeout=T)
            r.raise_for_status()
            data = r.json()
            for tok in chunk:
                entry = data.get(tok, {})
                # BUY = best ask, SELL = best bid
                ask = float(entry.get("BUY", 0) or 0)
                bid = float(entry.get("SELL", 0) or 0)
                prices[tok] = {"ask": ask, "bid": bid}
        except Exception as e:
            print(f"  WARN: batch prices failed: {e}")
        if i + batch_size < len(token_ids):
            time.sleep(0.15)
    return prices


def stage2(candidates: List[dict]) -> List[dict]:
    """Compute a+b in both directions for each matched pair."""
    print("\n--- STAGE 2: bulk top-of-book screen ---")

    if not candidates:
        print("  No candidates to screen.")
        return []

    # Collect all Polymarket tokens we need prices for
    all_tokens = set()
    for c in candidates:
        all_tokens.add(c["poly"]["yes_token"])
        all_tokens.add(c["poly"]["no_token"])

    print(f"  Fetching Polymarket CLOB prices for {len(all_tokens)} tokens...")
    poly_prices = _batch_poly_prices(list(all_tokens))

    # Compute a+b for each candidate in both directions
    results = []
    for c in candidates:
        k = c["kalshi"]
        p = c["poly"]

        # Kalshi prices (from market listing — top-of-book)
        k_yes_ask = k["yes_ask"]
        k_no_ask = k["no_ask"]

        # Polymarket prices (from CLOB batch)
        p_yes_info = poly_prices.get(p["yes_token"], {})
        p_no_info = poly_prices.get(p["no_token"], {})
        p_yes_ask = p_yes_info.get("ask", 0) if isinstance(p_yes_info, dict) else 0
        p_no_ask = p_no_info.get("ask", 0) if isinstance(p_no_info, dict) else 0

        # Direction A: buy YES on Polymarket + buy NO on Kalshi
        ab_a = round(p_yes_ask + k_no_ask, 4) if (p_yes_ask and k_no_ask) else 99.0
        # Direction B: buy YES on Kalshi + buy NO on Polymarket
        ab_b = round(k_yes_ask + p_no_ask, 4) if (k_yes_ask and p_no_ask) else 99.0

        best_ab = min(ab_a, ab_b)
        best_dir = "A" if ab_a <= ab_b else "B"

        c["ab_a"] = ab_a
        c["ab_b"] = ab_b
        c["best_ab"] = best_ab
        c["best_dir"] = best_dir
        c["p_yes_ask"] = p_yes_ask
        c["p_no_ask"] = p_no_ask
        results.append(c)

    # Distribution
    abs_all = [c["best_ab"] for c in results if c["best_ab"] < 90]
    if not abs_all:
        print("  No valid a+b values computed.")
        return results

    abs_all.sort()
    import statistics
    med = statistics.median(abs_all)
    below_1 = sum(1 for a in abs_all if a < 1.0)
    below_101 = sum(1 for a in abs_all if a < 1.01)

    print(f"\n  === a+b DISTRIBUTION ({len(abs_all)} pairs) ===")
    print(f"  min    : {abs_all[0]:.4f}")
    print(f"  median : {med:.4f}")
    print(f"  max    : {abs_all[-1]:.4f}")
    print(f"  a+b < 1.00 (gross gap): {below_1}")
    print(f"  a+b < 1.01            : {below_101}")

    # Top 10 tightest
    results_sorted = sorted(results, key=lambda c: c["best_ab"])
    print(f"\n  === 10 TIGHTEST PAIRS ===")
    print(f"  {'#':>2} {'a+b':>6} {'dir':>3}  {'Kalshi':>7}+{'Poly':>6}  {'Kalshi ticker':<42s} outcome")
    for i, c in enumerate(results_sorted[:10]):
        k = c["kalshi"]
        if c["best_dir"] == "A":
            ya, na = c["p_yes_ask"], k["no_ask"]
            src = "P+K"
        else:
            ya, na = k["yes_ask"], c["p_no_ask"]
            src = "K+P"
        print(f"  {i+1:>2} {c['best_ab']:>6.4f}  {c['best_dir']:>1}   "
              f"${ya:.2f}+${na:.2f}  {k['ticker']:<42s} {k['outcome']}")

    # Save enriched candidates
    with open("candidates.json", "w") as f:
        json.dump(results, f, indent=2, default=str)

    return results


# ---------------------------------------------------------------------------
# Stage 3 — add promising pairs to config.yaml for observation
# ---------------------------------------------------------------------------

def stage3(results: List[dict], threshold: float = 1.01):
    """Add pairs with best a+b < threshold to config.yaml."""
    print(f"\n--- STAGE 3: observe pairs with a+b < {threshold} ---")

    promising = [c for c in results if c["best_ab"] < threshold]
    if not promising:
        print("  No pairs below threshold. Nothing to add.")
        return

    print(f"  {len(promising)} pair(s) qualify.")

    import yaml
    with open("config.yaml") as f:
        cfg = yaml.safe_load(f)

    # Remove any previous auto-matched pairs
    cfg["pairs"] = [
        p for p in cfg.get("pairs", [])
        if not p.get("pair_id", "").startswith("auto-")
    ]

    today = time.strftime("%Y-%m-%d")

    for c in promising:
        k = c["kalshi"]
        p = c["poly"]
        poly_ref = f"{p['yes_token']}:{p['no_token']}"
        base_id = k["ticker"].lower().replace("kxwcgame-", "wc-")

        # Direction A: YES=Poly, NO=Kalshi
        if c["ab_a"] < threshold:
            cfg["pairs"].append({
                "pair_id": f"auto-{base_id}-dirA",
                "yes_venue": "polymarket",
                "yes_ref": poly_ref,
                "no_venue": "kalshi",
                "no_ref": k["ticker"],
                "poly_fee_rate": 0.01,
                "q_estimate": 0.05,
                "max_pairs_per_trade": 100,
                "enabled": True,
                "verified_on": today,
                "revet_days": 7,
                "resolution_notes": "AUTO-MATCHED, NOT vetted — verify resolution first.",
            })

        # Direction B: YES=Kalshi, NO=Poly
        if c["ab_b"] < threshold:
            cfg["pairs"].append({
                "pair_id": f"auto-{base_id}-dirB",
                "yes_venue": "kalshi",
                "yes_ref": k["ticker"],
                "no_venue": "polymarket",
                "no_ref": poly_ref,
                "poly_fee_rate": 0.01,
                "q_estimate": 0.05,
                "max_pairs_per_trade": 100,
                "enabled": True,
                "verified_on": today,
                "revet_days": 7,
                "resolution_notes": "AUTO-MATCHED, NOT vetted — verify resolution first.",
            })

    with open("config.yaml", "w") as f:
        yaml.dump(cfg, f, default_flow_style=False, sort_keys=False,
                  allow_unicode=True)

    auto_count = sum(1 for p in cfg["pairs"] if p.get("pair_id", "").startswith("auto-"))
    print(f"  Wrote {auto_count} auto-matched pair(s) to config.yaml")

    # Compute observation interval
    n = max(auto_count, 1)
    interval = max(3, round(n * 0.5))
    print(f"  Recommended: python run.py --mode live --transport poll"
          f" --duration 600 --interval {interval}")


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def main():
    candidates = stage1()
    results = stage2(candidates)
    stage3(results)
    return 0


if __name__ == "__main__":
    sys.exit(main())
