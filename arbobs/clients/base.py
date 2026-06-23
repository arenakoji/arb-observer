"""Normalized data types and the read-only client interface.

A BookSnapshot now carries the full ASK LADDER for each side (cheapest first),
not just top-of-book, so the detector can price realistic depth-aware fills.
Prices are dollars in [0, 1]; sizes are integer contracts.
"""
from __future__ import annotations

import time
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import List, Optional, Tuple

Level = Tuple[float, int]   # (price, size)


@dataclass(frozen=True)
class BookSnapshot:
    venue: str
    market_id: str
    ts: float                              # epoch seconds of this snapshot
    yes_ask_levels: List[Level] = field(default_factory=list)  # ascending price
    no_ask_levels: List[Level] = field(default_factory=list)

    # --- top-of-book convenience (derived) ---
    @property
    def yes_ask(self) -> Optional[float]:
        return self.yes_ask_levels[0][0] if self.yes_ask_levels else None

    @property
    def yes_ask_size(self) -> int:
        return self.yes_ask_levels[0][1] if self.yes_ask_levels else 0

    @property
    def no_ask(self) -> Optional[float]:
        return self.no_ask_levels[0][0] if self.no_ask_levels else None

    @property
    def no_ask_size(self) -> int:
        return self.no_ask_levels[0][1] if self.no_ask_levels else 0


def sort_asks(levels: List[Level]) -> List[Level]:
    """Cheapest-first; drop malformed/empty levels."""
    clean = [(float(p), int(s)) for p, s in levels if s and s > 0]
    return sorted(clean, key=lambda x: x[0])


class ReadClient(ABC):
    name: str = "base"

    @abstractmethod
    def get_book(self, market_id: str) -> Optional[BookSnapshot]:
        raise NotImplementedError


def now() -> float:
    return time.time()
