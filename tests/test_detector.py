from arbobs.detector import evaluate
from arbobs.registry import Pair


def make_pair(q_estimate=0.004, max_pairs=200):
    return Pair(pair_id="t", yes_venue="polymarket", yes_ref="x",
                no_venue="kalshi", no_ref="y", poly_fee_rate=0.01,
                q_estimate=q_estimate, max_pairs_per_trade=max_pairs, enabled=True)


def test_no_liquidity_returns_none():
    assert evaluate(make_pair(), [], [(0.5, 10)]) is None
    assert evaluate(make_pair(), [(0.46, 100)], []) is None


def test_positive_edge_flagged():
    ev = evaluate(make_pair(), [(0.46, 500)], [(0.50, 500)])
    assert ev is not None and ev.net > 0 and ev.is_opportunity and ev.gated_ok


def test_no_edge_not_flagged():
    ev = evaluate(make_pair(), [(0.50, 500)], [(0.50, 500)])
    assert ev is not None and ev.net < 0 and not ev.is_opportunity


def test_mismatch_gate_blocks_thin_edge():
    ev = evaluate(make_pair(q_estimate=0.05), [(0.47, 500)], [(0.50, 500)])
    assert ev is not None and not ev.gated_ok and not ev.is_opportunity


def test_depth_aware_avg_price_worse_than_top():
    # cheap top level is tiny; deeper level is pricier -> avg fill > top-of-book
    ev = evaluate(make_pair(max_pairs=1000),
                  [(0.40, 5), (0.50, 1000)], [(0.45, 1000)])
    assert ev is not None
    assert ev.a > 0.40                      # average dragged above the 5-lot top
