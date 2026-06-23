"""Read-only Polymarket market-data client (public CLOB endpoints, no auth).

Each outcome is a separate token_id with its own book. /book returns
{"bids":[{"price","size"},...], "asks":[{"price","size"},...]} with STRING
fields. market_id is "YES_TOKEN_ID:NO_TOKEN_ID".
"""
from __future__ import annotations

from typing import List, Optional

import requests

from .base import BookSnapshot, Level, ReadClient, now, sort_asks


def parse_ask_ladder(payload: dict) -> List[Level]:
    """Pure parser: raw /book JSON -> ascending ask ladder."""
    out = []
    for lvl in (payload.get("asks") or []):
        try:
            out.append((float(lvl["price"]), int(float(lvl["size"]))))
        except (KeyError, TypeError, ValueError):
            continue
    return sort_asks(out)


class PolymarketReadClient(ReadClient):
    name = "polymarket"
    CLOB = "https://clob.polymarket.com"

    def __init__(self, clob: Optional[str] = None, timeout: float = 5.0):
        self.clob = clob or self.CLOB
        self.timeout = timeout
        self.session = requests.Session()
        self.last_error: Optional[str] = None

    def _ladder(self, token_id: str) -> List[Level]:
        try:
            r = self.session.get(f"{self.clob}/book",
                                 params={"token_id": token_id},
                                 timeout=self.timeout)
            r.raise_for_status()
            return parse_ask_ladder(r.json() or {})
        except (requests.RequestException, ValueError) as e:
            self.last_error = f"{type(e).__name__}: {e}"
            return []

    def get_book(self, market_id: str) -> Optional[BookSnapshot]:
        try:
            yes_token, no_token = market_id.split(":", 1)
        except ValueError:
            self.last_error = "market_id must be 'YES_TOKEN_ID:NO_TOKEN_ID'"
            return None
        yes_asks = self._ladder(yes_token)
        no_asks = self._ladder(no_token)
        if not yes_asks and not no_asks:
            return None
        return BookSnapshot(venue=self.name, market_id=market_id, ts=now(),
                            yes_ask_levels=yes_asks, no_ask_levels=no_asks)
