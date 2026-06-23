"""Pure, depth-aware arbitrage detection with the mismatch-probability gate.

Given the YES-leg ask ladder, the NO-leg ask ladder, and a vetted Pair, find the
profit-maximizing size, price it across real depth, and decide whether a real,
after-fee, mismatch-gated opportunity exists.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import List, Optional, Tuple

from .microstructure import best_fill
from .registry import Pair

Level = Tuple[float, int]


@dataclass(frozen=True)
class Eval:
    pair_id: str
    a: float            # avg fill price, YES leg (depth-aware)
    b: float            # avg fill price, NO leg
    n: int              # profit-maximizing size after depth
    combined: float     # a + b
    gross: float        # gross $ edge for n
    fees: float         # total fees + gas for n
    net: float          # net $ edge for n
    pi_net: float       # net per pair
    q_star: float       # break-even mismatch probability
    gated_ok: bool      # q_estimate < q_star
    is_opportunity: bool


def evaluate(pair: Pair, yes_levels: List[Level], no_levels: List[Level],
             gas: float = 0.40, buffer: float = 0.005) -> Optional[Eval]:
    if not yes_levels or not no_levels:
        return None

    plan = best_fill(yes_levels, no_levels, pair.max_pairs_per_trade,
                     pair.yes_venue, pair.no_venue, pair.poly_fee_rate, gas)
    if plan is None or plan.n <= 0:
        return None

    pi_net = plan.net / plan.n
    L = plan.a_avg + plan.b_avg                 # ~full outlay lost on mismatch
    q_star = pi_net / (pi_net + L) if pi_net > 0 else 0.0
    gated_ok = pair.q_estimate < q_star
    is_opp = (plan.net > buffer * plan.n) and gated_ok

    return Eval(
        pair_id=pair.pair_id, a=plan.a_avg, b=plan.b_avg, n=plan.n,
        combined=plan.a_avg + plan.b_avg,
        gross=(1.0 - (plan.a_avg + plan.b_avg)) * plan.n,
        fees=plan.fee_yes + plan.fee_no + gas, net=plan.net,
        pi_net=pi_net, q_star=q_star, gated_ok=gated_ok, is_opportunity=is_opp,
    )
