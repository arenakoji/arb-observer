"""Synthetic order-book generator with multi-level depth, for offline testing."""
from __future__ import annotations

import random
from typing import Dict, List, Optional

from .base import BookSnapshot, Level, ReadClient, now, sort_asks


class _Latent:
    def __init__(self, seed: int):
        self.rng = random.Random(seed)
        self.p: Dict[str, float] = {}

    def prob(self, key: str) -> float:
        cur = self.p.get(key, 0.5) + self.rng.gauss(0, 0.01)
        cur = min(0.95, max(0.05, cur))
        self.p[key] = cur
        return cur


class SimulatedClient(ReadClient):
    def __init__(self, name: str, latent: _Latent,
                 spread: float = 0.01, noise: float = 0.015, seed: int = 0):
        self.name = name
        self.latent = latent
        self.spread = spread
        self.noise = noise
        self.rng = random.Random(seed)

    def _ladder(self, base: float) -> List[Level]:
        base = min(0.99, max(0.01, base))
        levels = []
        for i in range(3):                       # 3 levels of depth
            price = min(0.99, base + i * 0.01)
            size = self.rng.randint(40, 250)
            levels.append((round(price, 3), size))
        return sort_asks(levels)

    def get_book(self, market_id: str) -> Optional[BookSnapshot]:
        p = self.latent.prob(market_id)
        yes_base = p + self.spread / 2 + self.rng.gauss(0, self.noise)
        no_base = (1 - p) + self.spread / 2 + self.rng.gauss(0, self.noise)
        return BookSnapshot(venue=self.name, market_id=market_id, ts=now(),
                            yes_ask_levels=self._ladder(yes_base),
                            no_ask_levels=self._ladder(no_base))


def make_sim_pair(seed: int = 42):
    latent = _Latent(seed)
    return {"polymarket": SimulatedClient("polymarket", latent, seed=seed + 1),
            "kalshi": SimulatedClient("kalshi", latent, seed=seed + 2)}
