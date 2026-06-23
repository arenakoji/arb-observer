"""Cross-platform market matcher and top-of-book screener.

Pure matching logic (no network I/O) lives here so it can be unit-tested.
The CLI (discover.py at repo root) calls these functions and handles I/O.
"""
from __future__ import annotations

import re
from typing import Dict, List, Optional, Tuple

# ---------------------------------------------------------------------------
# Team-name normalisation  (3-letter FIFA codes)
# ---------------------------------------------------------------------------
TEAM_ALIASES: Dict[str, str] = {
    "civ": "CIV",   # Ivory Coast
    "rsa": "RSA",   # South Africa
    "sui": "SUI",   # Switzerland
}


def canon_team(code: str) -> str:
    """Canonical uppercase 3-letter team code."""
    c = code.strip().upper()
    return TEAM_ALIASES.get(code.strip().lower(), c)


# ---------------------------------------------------------------------------
# Kalshi ticker parser
# ---------------------------------------------------------------------------
# KXWCGAME-26JUN25TURUSA-USA
_KALSHI_RE = re.compile(
    r"KXWCGAME-(\d{2})([A-Z]{3})(\d{2})([A-Z]{3})([A-Z]{3})-([A-Z]+)"
)
_MONTHS = {
    "JAN": "01", "FEB": "02", "MAR": "03", "APR": "04",
    "MAY": "05", "JUN": "06", "JUL": "07", "AUG": "08",
    "SEP": "09", "OCT": "10", "NOV": "11", "DEC": "12",
}


def parse_kalshi_ticker(ticker: str) -> Optional[Tuple[str, str, str, str]]:
    """Parse a KXWCGAME ticker into (date, team_a, team_b, outcome).

    Returns None if the ticker doesn't match the expected format.
    outcome is a team code or 'DRAW'.
    """
    m = _KALSHI_RE.match(ticker)
    if not m:
        return None
    yy, mon, dd, t1, t2, out = m.groups()
    month = _MONTHS.get(mon)
    if not month:
        return None
    date = f"20{yy}-{month}-{dd}"
    outcome = "DRAW" if out == "TIE" else canon_team(out)
    return date, canon_team(t1), canon_team(t2), outcome


# ---------------------------------------------------------------------------
# Polymarket slug parser
# ---------------------------------------------------------------------------
# fifwc-tur-usa-2026-06-25-usa  or  fifwc-tur-usa-2026-06-25-draw
_POLY_SLUG_RE = re.compile(
    r"fifwc-([a-z]+)-([a-z]+)-(\d{4}-\d{2}-\d{2})-(.*)"
)


def parse_poly_slug(slug: str) -> Optional[Tuple[str, str, str, str]]:
    """Parse a Polymarket fifwc-* slug into (date, team_a, team_b, outcome).

    Returns None if the slug doesn't match.
    outcome is a team code or 'DRAW'.
    """
    m = _POLY_SLUG_RE.match(slug)
    if not m:
        return None
    t1, t2, date, tail = m.groups()
    outcome = "DRAW" if tail == "draw" else canon_team(tail)
    return date, canon_team(t1), canon_team(t2), outcome


# ---------------------------------------------------------------------------
# Matching
# ---------------------------------------------------------------------------

def match_key(date: str, t1: str, t2: str, outcome: str) -> str:
    """Canonical match key: sorted team pair + date + outcome."""
    pair = tuple(sorted([t1, t2]))
    return f"{date}|{pair[0]}-{pair[1]}|{outcome}"


def match_markets(
    kalshi_parsed: List[Tuple[str, dict]],
    poly_parsed: List[Tuple[str, dict]],
) -> List[dict]:
    """Match Kalshi and Polymarket markets by (date, team pair, outcome).

    kalshi_parsed: list of (match_key, kalshi_market_info)
    poly_parsed:   list of (match_key, poly_market_info)

    Returns list of {"key": ..., "kalshi": ..., "poly": ...} dicts.
    """
    k_by_key = {}
    for key, info in kalshi_parsed:
        k_by_key[key] = info

    p_by_key = {}
    for key, info in poly_parsed:
        p_by_key[key] = info

    matched = []
    for key in sorted(set(k_by_key) & set(p_by_key)):
        matched.append({
            "key": key,
            "kalshi": k_by_key[key],
            "poly": p_by_key[key],
        })
    return matched
