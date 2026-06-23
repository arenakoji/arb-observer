import math

from arbobs.fees import kalshi_taker_fee, polymarket_fee, net_edge


def test_kalshi_fee_peaks_at_midpoint():
    # 0.07 * 0.5 * 0.5 = 0.0175 per contract; peak of C(1-C) is at 0.5
    f_mid = kalshi_taker_fee(0.50, 1000)
    f_edge = kalshi_taker_fee(0.10, 1000)
    assert f_mid > f_edge
    # aggregate: 0.0175 * 1000 = 17.50 (already whole cents)
    assert math.isclose(f_mid, 17.50, abs_tol=1e-9)


def test_kalshi_fee_rounds_up_total():
    # 0.07 * 0.5 * 0.5 * 1 = 0.0175 -> ceil to cent = 0.02
    assert math.isclose(kalshi_taker_fee(0.50, 1), 0.02, abs_tol=1e-9)


def test_kalshi_fee_zero_contracts():
    assert kalshi_taker_fee(0.5, 0) == 0.0


def test_polymarket_fee_linear():
    assert math.isclose(polymarket_fee(0.50, 1000, 0.01), 5.0, abs_tol=1e-9)
    assert polymarket_fee(0.5, 1000, 0.0) == 0.0


def test_net_edge():
    # a+b = 0.96 -> gross 0.04/pair; 1000 pairs = $40 gross
    n = 1000
    fee_a = polymarket_fee(0.46, n, 0.01)    # 4.60
    fee_b = kalshi_taker_fee(0.50, n)        # 17.50
    net = net_edge(0.46, 0.50, fee_a, fee_b, gas=0.40, n=n)
    # 40 - 4.60 - 17.50 - 0.40 = 17.50
    assert math.isclose(net, 17.50, abs_tol=1e-6)
