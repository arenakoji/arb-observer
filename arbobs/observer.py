"""Async observation loop.

Reads cached snapshots from per-venue feeds (polling or WebSocket), prices a
depth-aware fill, logs every poll with leg-to-leg latency and book freshness,
and prints when an opportunity opens/closes. Never places an order.
"""
from __future__ import annotations

import asyncio
import json
import sys
import time
from typing import Dict, List

from .detector import Eval, evaluate
from .registry import Pair


class AsyncObserver:
    def __init__(self, feeds_by_venue: Dict[str, object], pairs: List[Pair],
                 out_path: str, gas: float = 0.40, buffer: float = 0.005):
        self.feeds = feeds_by_venue
        self.pairs = [p for p in pairs if p.enabled]
        self.out_path = out_path
        self.gas = gas
        self.buffer = buffer
        self._open: Dict[str, float] = {}
        self._no_data: Dict[str, int] = {}

    def _unique_feeds(self):
        seen, out = set(), []
        for f in self.feeds.values():
            if id(f) not in seen:
                seen.add(id(f))
                out.append(f)
        return out

    def _tick(self, fh):
        t = time.time()
        for pair in self.pairs:
            yf = self.feeds.get(pair.yes_venue)
            nf = self.feeds.get(pair.no_venue)
            ys = yf.snapshot(pair.yes_ref) if yf else None
            ns = nf.snapshot(pair.no_ref) if nf else None
            if ys is None or ns is None:
                self._no_data[pair.pair_id] = self._no_data.get(pair.pair_id, 0) + 1
                continue
            ev = evaluate(pair, ys.yes_ask_levels, ns.no_ask_levels,
                          gas=self.gas, buffer=self.buffer)
            if ev is None:
                self._no_data[pair.pair_id] = self._no_data.get(pair.pair_id, 0) + 1
                continue
            skew = abs(ys.ts - ns.ts)            # leg-to-leg timestamp skew
            age = t - min(ys.ts, ns.ts)          # staleness of the older leg
            self._log(fh, ev, skew, age)
            self._announce(ev, skew)

    def _log(self, fh, ev: Eval, skew: float, age: float):
        fh.write(json.dumps({
            "ts": time.time(), "pair_id": ev.pair_id,
            "a": round(ev.a, 4), "b": round(ev.b, 4),
            "combined": round(ev.combined, 4), "n": ev.n,
            "gross": round(ev.gross, 4), "fees": round(ev.fees, 4),
            "net": round(ev.net, 4), "pi_net": round(ev.pi_net, 5),
            "q_star": round(ev.q_star, 5), "gated_ok": ev.gated_ok,
            "opp": ev.is_opportunity,
            "leg_skew_s": round(skew, 3), "book_age_s": round(age, 3),
        }) + "\n")
        fh.flush()

    def _announce(self, ev: Eval, skew: float):
        opened = ev.pair_id in self._open
        if ev.is_opportunity and not opened:
            self._open[ev.pair_id] = time.time()
            print(f"[OPEN ] {ev.pair_id}  a+b={ev.combined:.3f}  net=${ev.net:.2f} "
                  f"({ev.n} pairs)  q*={ev.q_star:.3%}  skew={skew*1000:.0f}ms")
        elif not ev.is_opportunity and opened:
            dur = time.time() - self._open.pop(ev.pair_id)
            print(f"[CLOSE] {ev.pair_id}  survived {dur:.1f}s")

    async def run(self, duration: float, eval_interval: float = 0.25):
        feeds = self._unique_feeds()
        print(f"Observing {len(self.pairs)} pair(s) for {duration:.0f}s "
              f"(eval every {eval_interval:.2f}s) -> {self.out_path}")
        for f in feeds:
            await f.start()
        end = time.time() + duration
        try:
            with open(self.out_path, "w") as fh:
                while time.time() < end:
                    self._tick(fh)
                    await asyncio.sleep(eval_interval)
        except KeyboardInterrupt:
            print("\nInterrupted; flushing log.", file=sys.stderr)
        finally:
            for f in feeds:
                await f.stop()
        if self._no_data:
            print("\nNote: pairs with no usable book (not found, closed, "
                  "illiquid, or unreachable):")
            for pid, cnt in self._no_data.items():
                print(f"  {pid}: {cnt} empty eval(s) -- verify ref with probe.py.")
        print("Done.")
