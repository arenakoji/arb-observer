"""Vetted-pair registry.

A pair is a market on each venue that YOU have personally verified resolves
identically (Module-5 checklist). Auto-matching by title is forbidden: that is
exactly how a hedge turns into two losing bets.

Each pair specifies which venue carries the YES leg and which carries the NO
leg, the live Polymarket fee rate, and your honest mismatch-probability
estimate `q_estimate`. The detector refuses any pair where q_estimate >= q*.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime
from typing import List, Optional


@dataclass(frozen=True)
class Pair:
    pair_id: str
    yes_venue: str          # venue that carries the YES leg
    yes_ref: str            # market id/ticker/token on that venue
    no_venue: str           # venue that carries the NO leg
    no_ref: str
    poly_fee_rate: float    # live Polymarket fractional fee for this market
    q_estimate: float       # your honest mismatch probability
    max_pairs_per_trade: int
    enabled: bool
    resolution_notes: str = ""
    verified_on: str = ""   # ISO date you last vetted the resolution match
    revet_days: int = 30    # re-vet cadence; rulebooks/oracle Qs can change

    def validate(self) -> None:
        if self.yes_venue == self.no_venue and self.yes_ref == self.no_ref:
            return                              # same-platform YES+NO: safest case
        if not (0.0 <= self.q_estimate < 1.0):
            raise ValueError(f"{self.pair_id}: q_estimate must be in [0,1)")
        if self.max_pairs_per_trade <= 0:
            raise ValueError(f"{self.pair_id}: max_pairs_per_trade must be > 0")

    def is_same_platform(self) -> bool:
        return self.yes_venue == self.no_venue and self.yes_ref == self.no_ref

    def revet_warning(self) -> Optional[str]:
        """Return a warning string if the resolution vetting is stale/missing."""
        if self.is_same_platform():
            return None                         # one resolver, no mismatch to vet
        if not self.verified_on:
            return f"{self.pair_id}: resolution never vetted (set verified_on)."
        try:
            vetted = datetime.fromisoformat(self.verified_on).date()
        except ValueError:
            return f"{self.pair_id}: verified_on '{self.verified_on}' is not ISO date."
        age = (date.today() - vetted).days
        if age > self.revet_days:
            return (f"{self.pair_id}: resolution vetted {age}d ago "
                    f"(> {self.revet_days}d) -- re-verify before trusting.")
        return None


def load_pairs(raw: list) -> List[Pair]:
    pairs: List[Pair] = []
    for item in raw:
        p = Pair(
            pair_id=item["pair_id"],
            yes_venue=item["yes_venue"],
            yes_ref=item["yes_ref"],
            no_venue=item["no_venue"],
            no_ref=item["no_ref"],
            poly_fee_rate=float(item.get("poly_fee_rate", 0.0)),
            q_estimate=float(item.get("q_estimate", 0.0)),
            max_pairs_per_trade=int(item.get("max_pairs_per_trade", 100)),
            enabled=bool(item.get("enabled", True)),
            resolution_notes=item.get("resolution_notes", ""),
            verified_on=item.get("verified_on", ""),
            revet_days=int(item.get("revet_days", 30)),
        )
        p.validate()
        pairs.append(p)
    return pairs
