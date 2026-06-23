"""Read-only Kalshi market-data client (public endpoints, no auth needed).

Kalshi returns BIDS only; asks are implied by the YES+NO=$1 duality, so the
full YES ask ladder = {(1 - no_bid_price, size)} and the NO ask ladder =
{(1 - yes_bid_price, size)}, each sorted cheapest-first.

Handles BOTH response shapes:
  legacy   : {"orderbook": {"yes": [[cents, size], ...], "no": [...]}}
  fixed-pt : {"orderbook_fp": {"yes_dollars": [["0.42","13.00"], ...], ...}}
"""
from __future__ import annotations

from typing import List, Optional, Tuple

import requests

from .base import BookSnapshot, Level, ReadClient, now, sort_asks

# (yes_ask_levels, no_ask_levels)
Parsed = Tuple[List[Level], List[Level]]


def parse_orderbook(payload: dict) -> Parsed:
    """Pure parser: raw Kalshi orderbook JSON -> (yes_asks, no_asks) ladders."""
    fp = payload.get("orderbook_fp")
    if fp is not None:
        yes_bids_raw = fp.get("yes_dollars") or []
        no_bids_raw = fp.get("no_dollars") or []

        def price(x):
            return float(x)
    else:
        ob = payload.get("orderbook") or {}
        yes_bids_raw = ob.get("yes") or []
        no_bids_raw = ob.get("no") or []

        def price(x):
            return float(x) / 100.0

    def implied_asks(bids):
        out = []
        for lvl in bids:
            if not lvl or len(lvl) < 2:
                continue
            out.append((round(1.0 - price(lvl[0]), 4), int(float(lvl[1]))))
        return sort_asks(out)

    yes_asks = implied_asks(no_bids_raw)   # YES ask implied from NO bid
    no_asks = implied_asks(yes_bids_raw)   # NO ask implied from YES bid
    return yes_asks, no_asks


class KalshiReadClient(ReadClient):
    name = "kalshi"
    BASE = "https://api.elections.kalshi.com/trade-api/v2"

    def __init__(self, base: Optional[str] = None, timeout: float = 5.0):
        self.base = base or self.BASE
        self.timeout = timeout
        self.session = requests.Session()
        self.last_error: Optional[str] = None

    def get_book(self, market_id: str) -> Optional[BookSnapshot]:
        url = f"{self.base}/markets/{market_id}/orderbook"
        try:
            r = self.session.get(url, timeout=self.timeout)
            r.raise_for_status()
            payload = r.json() or {}
        except (requests.RequestException, ValueError) as e:
            self.last_error = f"{type(e).__name__}: {e}"
            return None
        self.last_error = None
        yes_asks, no_asks = parse_orderbook(payload)
        return BookSnapshot(venue=self.name, market_id=market_id, ts=now(),
                            yes_ask_levels=yes_asks, no_ask_levels=no_asks)
