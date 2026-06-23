"""Transports that keep an in-memory book cache the observer reads from.

PollingFeed      - periodically calls a sync ReadClient (used for sim + REST).
PolymarketWsFeed - public WebSocket book stream + periodic REST resync backstop,
                   so the cache stays correct even if a WS message shape needs
                   live tuning. The WS only makes it fresher; REST guarantees it.

Kalshi's WebSocket requires authentication (Phase 2), so in read-only Phase 1
Kalshi runs on PollingFeed. The Kalshi WS *parser* is provided and tested below
so it is ready to wire up once credentials exist.

Each feed exposes the same surface:
    await feed.start();  feed.snapshot(market_id) -> BookSnapshot | None;  await feed.stop()
"""
from __future__ import annotations

import asyncio
import json
import time
from typing import Dict, List, Optional, Tuple

from .clients.base import BookSnapshot, Level, now, sort_asks
from .clients.kalshi import parse_orderbook
from .clients.polymarket import PolymarketReadClient
from .clients.base import ReadClient


# --------------------------- pure WS parsers ---------------------------------

def parse_poly_ws_book(event: dict) -> Optional[Tuple[str, List[Level]]]:
    """Polymarket market-channel 'book' event -> (asset_id, ask ladder).

    Tolerant of the documented shape: an event with asset_id and an asks array
    of {price, size} string pairs. Returns None for non-book events.
    """
    if not isinstance(event, dict):
        return None
    etype = event.get("event_type") or event.get("type")
    if etype not in (None, "book"):
        return None
    asset_id = event.get("asset_id") or event.get("market")
    if not asset_id or "asks" not in event:
        return None
    out = []
    for lvl in (event.get("asks") or []):
        try:
            out.append((float(lvl["price"]), int(float(lvl["size"]))))
        except (KeyError, TypeError, ValueError):
            continue
    return asset_id, sort_asks(out)


def parse_kalshi_ws_snapshot(msg: dict) -> Optional[Tuple[str, List[Level], List[Level]]]:
    """Kalshi 'orderbook_snapshot' message -> (ticker, yes_asks, no_asks).

    Adapts the snapshot payload to the REST parser. Delta application is Phase 2.
    """
    if not isinstance(msg, dict) or msg.get("type") != "orderbook_snapshot":
        return None
    body = msg.get("msg") or {}
    ticker = body.get("market_ticker") or body.get("ticker")
    yes_asks, no_asks = parse_orderbook({"orderbook": {
        "yes": body.get("yes") or [], "no": body.get("no") or []}})
    if not ticker:
        return None
    return ticker, yes_asks, no_asks


# ------------------------------- feeds ---------------------------------------

class PollingFeed:
    def __init__(self, client: ReadClient, market_ids: List[str], interval: float):
        self.client = client
        self.market_ids = market_ids
        self.interval = interval
        self._cache: Dict[str, BookSnapshot] = {}
        self._task: Optional[asyncio.Task] = None
        self._run = False

    async def start(self):
        self._run = True
        await self._poll_once()                  # seed immediately
        self._task = asyncio.create_task(self._loop())

    async def _loop(self):
        while self._run:
            await asyncio.sleep(self.interval)
            await self._poll_once()

    async def _poll_once(self):
        for mid in self.market_ids:
            snap = await asyncio.to_thread(self.client.get_book, mid)
            if snap is not None:
                self._cache[mid] = snap

    def snapshot(self, market_id: str) -> Optional[BookSnapshot]:
        return self._cache.get(market_id)

    async def stop(self):
        self._run = False
        if self._task:
            self._task.cancel()


class PolymarketWsFeed:
    WS = "wss://ws-subscriptions-clob.polymarket.com/ws/market"

    def __init__(self, market_ids: List[str], resync_s: float = 5.0):
        self.market_ids = market_ids
        self.resync_s = resync_s
        self._rest = PolymarketReadClient()
        self._tok: Dict[str, Tuple[float, List[Level]]] = {}   # token -> (ts, asks)
        self._pairs: Dict[str, Tuple[str, str]] = {}           # market_id -> (yes,no)
        for mid in market_ids:
            y, n = mid.split(":", 1)
            self._pairs[mid] = (y, n)
        self._tokens = sorted({t for p in self._pairs.values() for t in p})
        self._tasks: List[asyncio.Task] = []
        self._run = False

    async def start(self):
        self._run = True
        await self._resync_once()                # seed via REST (authoritative)
        self._tasks = [asyncio.create_task(self._resync_loop()),
                       asyncio.create_task(self._ws_loop())]

    async def _resync_once(self):
        for mid, (y, n) in self._pairs.items():
            snap = await asyncio.to_thread(self._rest.get_book, mid)
            if snap is not None:
                self._tok[y] = (snap.ts, snap.yes_ask_levels)
                self._tok[n] = (snap.ts, snap.no_ask_levels)

    async def _resync_loop(self):
        while self._run:
            await asyncio.sleep(self.resync_s)
            await self._resync_once()

    async def _ws_loop(self):
        try:
            import websockets
        except ImportError:
            return                               # WS optional; backstop covers it
        while self._run:
            try:
                async with websockets.connect(self.WS, ping_interval=20) as ws:
                    await ws.send(json.dumps({"type": "subscribe",
                                              "markets": self._tokens}))
                    async for raw in ws:
                        if not self._run:
                            break
                        self._ingest(raw)
            except Exception:
                await asyncio.sleep(2.0)          # reconnect; REST keeps us correct

    def _ingest(self, raw: str):
        try:
            data = json.loads(raw)
        except (ValueError, TypeError):
            return
        events = data if isinstance(data, list) else [data]
        for ev in events:
            parsed = parse_poly_ws_book(ev)
            if parsed is None:
                continue
            token, levels = parsed
            if token in self._tok:
                self._tok[token] = (now(), levels)

    def snapshot(self, market_id: str) -> Optional[BookSnapshot]:
        pair = self._pairs.get(market_id)
        if not pair:
            return None
        y, n = pair
        if y not in self._tok or n not in self._tok:
            return None
        ts = min(self._tok[y][0], self._tok[n][0])
        return BookSnapshot(venue="polymarket", market_id=market_id, ts=ts,
                            yes_ask_levels=self._tok[y][1],
                            no_ask_levels=self._tok[n][1])

    async def stop(self):
        self._run = False
        for t in self._tasks:
            t.cancel()
