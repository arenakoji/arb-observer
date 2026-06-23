from arbobs.clients.kalshi import parse_orderbook
from arbobs.clients.polymarket import parse_ask_ladder


def test_kalshi_fixed_point_ladders():
    payload = {"orderbook_fp": {
        "yes_dollars": [["0.4100", "10.00"], ["0.4200", "13.00"]],
        "no_dollars":  [["0.4500", "20.00"], ["0.5600", "17.00"]],
    }}
    yes_asks, no_asks = parse_orderbook(payload)
    # YES asks implied from NO bids: 1-0.56=0.44 (17), 1-0.45=0.55 (20)
    assert yes_asks[0] == (0.44, 17)
    assert yes_asks[1] == (0.55, 20)
    # NO asks implied from YES bids: 1-0.42=0.58 (13), 1-0.41=0.59 (10)
    assert no_asks[0] == (0.58, 13)


def test_kalshi_legacy_cents_ladders():
    payload = {"orderbook": {"yes": [[41, 10], [42, 13]],
                             "no":  [[45, 20], [56, 17]]}}
    yes_asks, no_asks = parse_orderbook(payload)
    assert yes_asks[0] == (0.44, 17)
    assert no_asks[0] == (0.58, 13)


def test_kalshi_empty():
    yes_asks, no_asks = parse_orderbook({"orderbook": {}})
    assert yes_asks == [] and no_asks == []


def test_polymarket_ladder_sorted_ascending():
    payload = {"asks": [{"price": "0.67", "size": "800"},
                        {"price": "0.66", "size": "300"}]}
    ladder = parse_ask_ladder(payload)
    assert ladder[0] == (0.66, 300)
    assert ladder[1] == (0.67, 800)


def test_polymarket_empty():
    assert parse_ask_ladder({"asks": []}) == []
    assert parse_ask_ladder({}) == []
