from datetime import date, timedelta

from arbobs.registry import Pair


def _pair(**kw):
    base = dict(pair_id="p", yes_venue="polymarket", yes_ref="x",
                no_venue="kalshi", no_ref="y", poly_fee_rate=0.01,
                q_estimate=0.01, max_pairs_per_trade=100, enabled=True)
    base.update(kw)
    return Pair(**base)


def test_same_platform_needs_no_vetting():
    p = _pair(yes_venue="kalshi", yes_ref="K", no_venue="kalshi", no_ref="K",
              q_estimate=0.0)
    assert p.is_same_platform()
    assert p.revet_warning() is None


def test_missing_verified_on_warns():
    assert "never vetted" in _pair(verified_on="").revet_warning()


def test_stale_vetting_warns():
    old = (date.today() - timedelta(days=60)).isoformat()
    assert "re-verify" in _pair(verified_on=old, revet_days=30).revet_warning()


def test_fresh_vetting_ok():
    recent = (date.today() - timedelta(days=3)).isoformat()
    assert _pair(verified_on=recent, revet_days=30).revet_warning() is None
