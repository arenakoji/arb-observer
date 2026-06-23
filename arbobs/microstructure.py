"""Depth-aware microstructure.

Real fills walk the book: taking more than the top level costs progressively
more. This module computes the *profit-maximizing* size and the average fill
prices for it, with level-aware fees, so the observer never overstates the edge
by assuming the whole size fills at best-of-book.
"""
from __future__ import annotations

import math
from dataclasses import dataclass
from typing import List, Optional, Tuple

Level = Tuple[float, int]


def average_fill(levels: List[Level], n: int):
    """Walk an ascending-price ladder to fill up to n contracts.

    Returns (filled, total_cost, fills) where fills is the list of
    (price, size) actually consumed.
    """
    filled, cost, fills = 0, 0.0, []
    for p, s in levels:
        if filled >= n:
            break
        take = min(s, n - filled)
        if take <= 0:
            continue
        filled += take
        cost += p * take
        fills.append((p, take))
    return filled, cost, fills


def kalshi_fee_fills(fills: List[Level]) -> float:
    """Kalshi taker fee summed per level (price-dependent), ceil on the total."""
    raw = sum(0.07 * p * (1.0 - p) * s for p, s in fills)
    return math.ceil(raw * 100) / 100.0


def polymarket_fee_fills(fills: List[Level], rate: float) -> float:
    return rate * sum(p * s for p, s in fills)


def venue_fee(venue: str, fills: List[Level], poly_rate: float) -> float:
    if venue == "kalshi":
        return kalshi_fee_fills(fills)
    if venue == "polymarket":
        return polymarket_fee_fills(fills, poly_rate)
    raise ValueError(f"unknown venue {venue}")


@dataclass(frozen=True)
class FillPlan:
    n: int
    a_avg: float       # avg fill price, YES leg
    b_avg: float       # avg fill price, NO leg
    fee_yes: float
    fee_no: float
    gas: float
    net: float         # net $ edge for the whole n-contract block


def _depth(levels: List[Level]) -> int:
    return sum(s for _, s in levels)


def best_fill(yes_levels: List[Level], no_levels: List[Level], max_pairs: int,
              yes_venue: str, no_venue: str, poly_rate: float,
              gas: float) -> Optional[FillPlan]:
    """Find the size in [1, cap] that maximizes net edge after depth + fees.

    Evaluates net at each cumulative-size breakpoint of either ladder (where the
    marginal price changes) plus the cap — the optimum is always at one of these.
    """
    cap = min(max_pairs, _depth(yes_levels), _depth(no_levels))
    if cap <= 0:
        return None

    breakpoints, c = set(), 0
    for _, s in yes_levels:
        c += s
        if c <= cap:
            breakpoints.add(c)
    c = 0
    for _, s in no_levels:
        c += s
        if c <= cap:
            breakpoints.add(c)
    breakpoints.add(cap)

    best: Optional[FillPlan] = None
    for n in sorted(b for b in breakpoints if b > 0):
        fy, cy, fills_y = average_fill(yes_levels, n)
        fn, cn, fills_n = average_fill(no_levels, n)
        if fy < n or fn < n:
            continue
        a_avg, b_avg = cy / n, cn / n
        fee_yes = venue_fee(yes_venue, fills_y, poly_rate)
        fee_no = venue_fee(no_venue, fills_n, poly_rate)
        net = (1.0 - (a_avg + b_avg)) * n - fee_yes - fee_no - gas
        if best is None or net > best.net:
            best = FillPlan(n, a_avg, b_avg, fee_yes, fee_no, gas, net)
    return best
