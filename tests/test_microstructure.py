from arbobs.microstructure import (average_fill, kalshi_fee_fills,
                                   polymarket_fee_fills, best_fill)


def test_average_fill_walks_levels():
    filled, cost, fills = average_fill([(0.40, 5), (0.50, 100)], 30)
    assert filled == 30
    # 5 @ .40 + 25 @ .50 = 2.0 + 12.5 = 14.5
    assert abs(cost - 14.5) < 1e-9
    assert fills == [(0.40, 5), (0.50, 25)]


def test_average_fill_capped_by_depth():
    filled, cost, fills = average_fill([(0.4, 5)], 30)
    assert filled == 5


def test_kalshi_fee_fills_levelwise():
    # one level, 1000 @ 0.50 -> 0.07*0.25*1000 = 17.50
    assert abs(kalshi_fee_fills([(0.50, 1000)]) - 17.50) < 1e-9


def test_polymarket_fee_fills():
    assert abs(polymarket_fee_fills([(0.5, 1000)], 0.01) - 5.0) < 1e-9


def test_best_fill_picks_profit_maximizing_size():
    # top levels arb (0.46+0.50<1), deeper levels do not (0.55+0.52>1).
    plan = best_fill([(0.46, 100), (0.55, 100)], [(0.50, 100), (0.52, 100)],
                     max_pairs=500, yes_venue="polymarket", no_venue="kalshi",
                     poly_rate=0.01, gas=0.40)
    assert plan is not None
    assert plan.n == 100                    # stops before the unprofitable depth
    assert plan.net > 0
