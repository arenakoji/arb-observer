"""Tests for arbobs.discover — name normaliser, ticker/slug parsers, matcher."""
from arbobs.discover import (
    canon_team,
    parse_kalshi_ticker,
    parse_poly_slug,
    match_key,
    match_markets,
)


# ---------------------------------------------------------------------------
# canon_team
# ---------------------------------------------------------------------------

def test_canon_basic():
    assert canon_team("usa") == "USA"
    assert canon_team("TUR") == "TUR"
    assert canon_team("  ger  ") == "GER"


def test_canon_aliases():
    assert canon_team("civ") == "CIV"
    assert canon_team("rsa") == "RSA"
    assert canon_team("sui") == "SUI"


# ---------------------------------------------------------------------------
# parse_kalshi_ticker
# ---------------------------------------------------------------------------

def test_kalshi_ticker_usa_win():
    r = parse_kalshi_ticker("KXWCGAME-26JUN25TURUSA-USA")
    assert r == ("2026-06-25", "TUR", "USA", "USA")


def test_kalshi_ticker_draw():
    r = parse_kalshi_ticker("KXWCGAME-26JUN25TURUSA-TIE")
    assert r == ("2026-06-25", "TUR", "USA", "DRAW")


def test_kalshi_ticker_bad_format():
    assert parse_kalshi_ticker("KXFED-26SEP-T4.25") is None
    assert parse_kalshi_ticker("") is None
    assert parse_kalshi_ticker("KXWCGAME-BADFORMAT") is None


# ---------------------------------------------------------------------------
# parse_poly_slug
# ---------------------------------------------------------------------------

def test_poly_slug_team_win():
    r = parse_poly_slug("fifwc-tur-usa-2026-06-25-usa")
    assert r == ("2026-06-25", "TUR", "USA", "USA")


def test_poly_slug_draw():
    r = parse_poly_slug("fifwc-tur-usa-2026-06-25-draw")
    assert r == ("2026-06-25", "TUR", "USA", "DRAW")


def test_poly_slug_bad_format():
    assert parse_poly_slug("not-a-fifwc-slug") is None
    assert parse_poly_slug("") is None


# ---------------------------------------------------------------------------
# match_key
# ---------------------------------------------------------------------------

def test_match_key_sorts_teams():
    k1 = match_key("2026-06-25", "USA", "TUR", "USA")
    k2 = match_key("2026-06-25", "TUR", "USA", "USA")
    assert k1 == k2
    assert k1 == "2026-06-25|TUR-USA|USA"


def test_match_key_different_outcomes():
    k1 = match_key("2026-06-25", "TUR", "USA", "USA")
    k2 = match_key("2026-06-25", "TUR", "USA", "DRAW")
    assert k1 != k2


# ---------------------------------------------------------------------------
# match_markets
# ---------------------------------------------------------------------------

def test_match_markets_basic():
    kalshi = [
        ("2026-06-25|TUR-USA|USA", {"ticker": "K1", "side": "kalshi"}),
        ("2026-06-25|TUR-USA|DRAW", {"ticker": "K2", "side": "kalshi"}),
    ]
    poly = [
        ("2026-06-25|TUR-USA|USA", {"slug": "P1", "side": "poly"}),
        ("2026-06-30|FRA-NOR|FRA", {"slug": "P2", "side": "poly"}),
    ]
    matched = match_markets(kalshi, poly)
    assert len(matched) == 1
    assert matched[0]["key"] == "2026-06-25|TUR-USA|USA"
    assert matched[0]["kalshi"]["ticker"] == "K1"
    assert matched[0]["poly"]["slug"] == "P1"


def test_match_markets_empty():
    assert match_markets([], []) == []
    assert match_markets([("k", {})], []) == []


def test_match_markets_multiple():
    keys = ["A", "B", "C"]
    kalshi = [(k, {"k": k}) for k in keys]
    poly = [(k, {"p": k}) for k in ["B", "C", "D"]]
    matched = match_markets(kalshi, poly)
    assert len(matched) == 2
    assert [m["key"] for m in matched] == ["B", "C"]
