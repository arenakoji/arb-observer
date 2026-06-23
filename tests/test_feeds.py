from arbobs.feeds import parse_poly_ws_book, parse_kalshi_ws_snapshot


def test_parse_poly_ws_book():
    ev = {"event_type": "book", "asset_id": "TOK123",
          "asks": [{"price": "0.67", "size": "800"},
                   {"price": "0.66", "size": "300"}],
          "bids": []}
    parsed = parse_poly_ws_book(ev)
    assert parsed is not None
    token, ladder = parsed
    assert token == "TOK123"
    assert ladder[0] == (0.66, 300)


def test_parse_poly_ws_book_ignores_non_book():
    assert parse_poly_ws_book({"event_type": "price_change"}) is None
    assert parse_poly_ws_book("nonsense") is None


def test_parse_kalshi_ws_snapshot():
    msg = {"type": "orderbook_snapshot",
           "msg": {"market_ticker": "KXTEST",
                   "yes": [[42, 13]], "no": [[56, 17]]}}
    parsed = parse_kalshi_ws_snapshot(msg)
    assert parsed is not None
    ticker, yes_asks, no_asks = parsed
    assert ticker == "KXTEST"
    assert yes_asks[0] == (0.44, 17)
    assert no_asks[0] == (0.58, 13)
