"""Fee math shared across the system.

All prices are in DOLLARS in [0, 1] (a $1-notional binary contract).
Reverify every constant against live platform docs before trusting with money.
"""
import math


def kalshi_taker_fee(price: float, contracts: int) -> float:
    """Kalshi taker fee.

    Kalshi rounds the fee UP on the order TOTAL, not per contract:
        fee = ceil( 0.07 * C * (1 - C) * N )  to the nearest cent
    Peaks at ~1.75 cents/contract at C = 0.50; cheaper toward the extremes.
    Maker fees are roughly 25% of this (not modelled here; we assume taker).
    """
    if contracts <= 0:
        return 0.0
    raw = 0.07 * price * (1.0 - price) * contracts
    return math.ceil(raw * 100) / 100.0


def polymarket_fee(price: float, contracts: int, rate: float) -> float:
    """Polymarket category-based fee, modelled conservatively as a taker fee.

    `rate` is the live fractional fee for THIS market's category (e.g. 0.01).
    Maker orders are often zero / rebated; pass rate=0.0 to model a maker leg.
    """
    if contracts <= 0:
        return 0.0
    return rate * price * contracts


def net_edge(a: float, b: float, fee_a: float, fee_b: float,
             gas: float, n: int) -> float:
    """Net dollar edge for an n-pair block.

    a = price paid for the YES leg, b = price paid for the NO leg.
    Gross edge per pair is (1 - (a + b)); subtract all frictions.
    """
    gross = (1.0 - (a + b)) * n
    return gross - fee_a - fee_b - gas
