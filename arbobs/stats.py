"""Summarize an observation log: the answer to 'is there any edge?'

Reports, per pair: how often a real (after-fee, mismatch-gated) opportunity
existed, how long opportunities survived, and the net-edge distribution. A
short, frequently-vanishing opportunity profile is the expected — and cheaply
learned — result for retail.
"""
from __future__ import annotations

import json
import statistics
from collections import defaultdict
from typing import Dict, List


def _episodes(flags_with_ts: List[tuple]) -> List[float]:
    """Group consecutive opportunity polls into episodes; return durations."""
    durations, start = [], None
    for ts, opp in flags_with_ts:
        if opp and start is None:
            start = ts
        elif not opp and start is not None:
            durations.append(ts - start)
            start = None
    if start is not None and flags_with_ts:
        durations.append(flags_with_ts[-1][0] - start)
    return durations


def summarize(log_path: str) -> Dict:
    rows = []
    with open(log_path) as fh:
        for line in fh:
            line = line.strip()
            if line:
                rows.append(json.loads(line))

    by_pair = defaultdict(list)
    for r in rows:
        by_pair[r["pair_id"]].append(r)

    report = {}
    for pair_id, prs in by_pair.items():
        prs.sort(key=lambda r: r["ts"])
        polls = len(prs)
        opp_rows = [r for r in prs if r["opp"]]
        durations = _episodes([(r["ts"], r["opp"]) for r in prs])
        nets = [r["net"] for r in opp_rows]
        report[pair_id] = {
            "polls": polls,
            "opportunity_polls": len(opp_rows),
            "opportunity_rate": (len(opp_rows) / polls) if polls else 0.0,
            "episodes": len(durations),
            "median_episode_s": statistics.median(durations) if durations else 0.0,
            "max_episode_s": max(durations) if durations else 0.0,
            "median_net_when_open": statistics.median(nets) if nets else 0.0,
            "max_net_when_open": max(nets) if nets else 0.0,
        }
    return report


def print_report(report: Dict) -> None:
    if not report:
        print("No rows logged.")
        return
    for pair_id, s in report.items():
        print(f"\n=== {pair_id} ===")
        print(f"  polls observed       : {s['polls']}")
        print(f"  opportunity polls    : {s['opportunity_polls']} "
              f"({s['opportunity_rate']:.1%})")
        print(f"  distinct episodes    : {s['episodes']}")
        print(f"  median episode length: {s['median_episode_s']:.1f}s")
        print(f"  max episode length   : {s['max_episode_s']:.1f}s")
        print(f"  median net when open : ${s['median_net_when_open']:.2f}")
        print(f"  max net when open    : ${s['max_net_when_open']:.2f}")
