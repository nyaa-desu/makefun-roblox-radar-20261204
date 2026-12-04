#!/usr/bin/env python3
"""Synthetic behaviour checks for main.py.

Builds three small snapshots with known shapes and asserts the ranking
behaves sensibly:

- quiet week: a sustained grower is picked, a one-day spike and a flat
  game are not.
- viral week: several sustained growers are picked, strongest first.
- no-breakout week: only flat, spiky and fading games -> empty list.

Also checks determinism (two runs, byte-identical output) and that the
program makes no network calls (it imports only json, math, os, sys).

Usage: python3 tests/synthetic.py
"""

import json
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ENTRY = os.path.dirname(HERE)
MAIN_PY = os.path.join(ENTRY, "main.py")


def game(gid, visits, fav_ratio, sess, days, daily):
    return {
        "id": gid,
        "name": "Game " + gid,
        "creator": "creator-" + gid,
        "visits": visits,
        "favorites": int(visits * fav_ratio),
        "avg_session_min": sess,
        "days_since_release": days,
        "daily_visits": daily,
    }


def established(gid, level):
    """A big flat game, used to set the platform drift near 1.0."""
    return game(gid, 50000, 0.04, 12.0, 400, [level] * 14)


def grower(gid, start, end, visits, fav=0.08, sess=18.0):
    """Steadily rising daily visits from start to end over 14 days."""
    daily = [round(start + (end - start) * i / 13.0) for i in range(14)]
    return game(gid, visits, fav, sess, 60, daily)


def spike(gid, base, spike_day, spike_size, visits):
    """Flat, except one huge day that fades back to base."""
    daily = [base] * 14
    daily[spike_day] = spike_size
    daily[spike_day + 1] = spike_size // 3
    return game(gid, visits, 0.04, 10.0, 90, daily)


def flat(gid, level, visits):
    return game(gid, visits, 0.04, 12.0, 200, [level] * 14)


def fading(gid, visits):
    daily = [3000, 2800, 2600, 2400, 2200, 2000, 1800,
             1600, 1400, 1200, 1000, 900, 800, 700]
    return game(gid, visits, 0.05, 12.0, 30, daily)


def run_main(snapshot):
    proc = subprocess.run(
        [sys.executable, MAIN_PY],
        input=json.dumps(snapshot), capture_output=True, text=True, timeout=30,
    )
    assert proc.returncode == 0, proc.stderr
    return proc.stdout


def check(name, snapshot, must_include=(), must_exclude=(), expect_empty=False):
    out1 = run_main(snapshot)
    out2 = run_main(snapshot)
    assert out1 == out2, name + ": output not deterministic"
    ranked = json.loads(out1)["ranked"]
    assert len(ranked) == len(set(ranked)) <= 10, name + ": bad list"
    if expect_empty:
        assert ranked == [], name + ": expected empty list, got %r" % (ranked,)
    for gid in must_include:
        assert gid in ranked, name + ": %s should be picked, got %r" % (gid, ranked)
    for gid in must_exclude:
        assert gid not in ranked, name + ": %s should not be picked" % gid
    print("%s: OK ranked=%r" % (name, ranked))
    return ranked


def main():
    base_est = [established("g900%02d" % i, 500) for i in range(20)]

    # Quiet week: one genuine grower, one spike, one flat game.
    quiet = {"snapshot_date": "2026-12-01",
             "games": base_est + [
                 grower("g10001", 300, 1400, 9000),
                 spike("g10002", 200, 11, 9000, 15000),
                 flat("g10003", 500, 20000),
             ]}
    ranked = check("quiet", quiet, must_include=("g10001",),
                   must_exclude=("g10002", "g10003"))
    assert ranked[0] == "g10001", "quiet: grower should rank first"

    # Viral week: three growers of different strength, strongest first.
    viral = {"snapshot_date": "2026-12-01",
             "games": base_est + [
                 grower("g20001", 200, 800, 5000),
                 grower("g20002", 400, 2000, 8000, fav=0.10, sess=22.0),
                 grower("g20003", 100, 900, 3000),
                 spike("g20004", 150, 12, 8000, 12000),
             ]}
    ranked = check("viral", viral,
                   must_include=("g20001", "g20002", "g20003"),
                   must_exclude=("g20004",))
    assert ranked.index("g20002") < ranked.index("g20001"), (
        "viral: strongest grower should rank first, got %r" % (ranked,))

    # No-breakout week: nothing genuinely rising -> empty list.
    none_week = {"snapshot_date": "2026-12-01",
                 "games": base_est + [
                     spike("g30001", 200, 10, 7000, 18000),
                     flat("g30002", 800, 22000),
                     fading("g30003", 20000),
                     grower("g30004", 100, 130, 5000),  # barely growing
                 ]}
    check("no-breakout", none_week, expect_empty=True)

    # No network imports in the shipped program.
    with open(MAIN_PY, "r", encoding="utf-8") as handle:
        source = handle.read()
    for banned in ("socket", "urllib", "requests", "http.client"):
        assert banned not in source, "main.py must not use " + banned
    print("no-network: OK")

    # Malformed or empty input still yields a valid empty answer.
    for bad in ("not json", "", '{"snapshot_date":"2026-12-01","games":[]}'):
        proc = subprocess.run(
            [sys.executable, MAIN_PY],
            input=bad, capture_output=True, text=True, timeout=30,
        )
        assert proc.returncode == 0, proc.stderr
        assert json.loads(proc.stdout) == {"ranked": []}, bad
    print("robust-input: OK")
    print("all synthetic checks passed")
    return 0


if __name__ == "__main__":
    sys.exit(main())
