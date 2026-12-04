#!/usr/bin/env python3
"""Practice runner: grade main.py on the kit's 13 public examples.

For each case it stages the input as /input/<id>.in would be staged in
grading (a temp input dir + temp output dir), runs main.py exactly as the
harness does (python3 main.py <in> <out>), then scores the answer with
the kit's reference checker:

    node <kit>/examples/reference/checker/pack/main.ts <input> <reference> <answer>

Prints the per-case DCG score and pass/fail at the case's bar (0.4 for
the practice snapshots, 1.0 for ex1), plus the total.

Usage: python3 tests/run_practice.py [kit-dir]
Defaults: kit dir is the unpacked competition kit next to the entry repo.
"""

import json
import math
import os
import subprocess
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
ENTRY = os.path.dirname(HERE)
MAIN_PY = os.path.join(ENTRY, "main.py")
DEFAULT_KIT = os.path.join(
    os.path.dirname(ENTRY), "kit",
    "u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4-kit",
)
CASES = ["ex1"] + ["p%02d" % i for i in range(1, 13)]


def dcg(picks, breakouts):
    """Same DCG formula the kit checker uses (reimplemented for display)."""
    if not breakouts:
        return 1.0 if not picks else 0.0
    num = sum(1.0 / math.log2(i + 2) for i, g in enumerate(picks)
              if g in breakouts)
    den = sum(1.0 / math.log2(i + 2)
              for i in range(max(len(picks), min(len(breakouts), 10))))
    return num / den if den else 0.0


def run_case(kit, case_id):
    in_path = os.path.join(kit, "examples", "input", case_id + ".in")
    ref_path = os.path.join(kit, "examples", "reference", case_id + ".out")
    with open(ref_path, "r", encoding="utf-8") as handle:
        ref = json.load(handle)
    breakouts = ref.get("breakouts") or ref.get("ranked", [])
    bar = ref.get("pass_at", 0.4) if case_id != "ex1" else 1.0
    with tempfile.TemporaryDirectory() as tmp:
        out_path = os.path.join(tmp, case_id + ".out")
        started = time.monotonic()
        proc = subprocess.run(
            [sys.executable, MAIN_PY, in_path, out_path],
            capture_output=True, text=True, timeout=30,
        )
        elapsed = time.monotonic() - started
        if proc.returncode != 0:
            return case_id, None, bar, len(breakouts), "main.py exited %d: %s" % (
                proc.returncode, proc.stderr.strip()[:200]), elapsed
        with open(out_path, "r", encoding="utf-8") as handle:
            answer = json.load(handle)
        picks = answer.get("ranked", answer) if isinstance(answer, dict) else answer
        # The checker must run while the temp dir (and the answer file
        # inside it) still exists.
        checker = os.path.join(kit, "examples", "reference", "checker",
                               "pack", "main.ts")
        proc = subprocess.run(
            ["node", checker, in_path, ref_path, out_path],
            capture_output=True, text=True, timeout=30,
        )
        note = proc.stdout.strip().splitlines()[-1] if proc.stdout.strip() else ""
    score = dcg(picks, set(breakouts))
    return case_id, score, bar, len(breakouts), note, elapsed


def main():
    kit = sys.argv[1] if len(sys.argv) > 1 else DEFAULT_KIT
    total = 0.0
    passes = 0
    for case_id in CASES:
        cid, score, bar, n_break, note, elapsed = run_case(kit, case_id)
        if score is None:
            print("%s: ERROR %s" % (cid, note))
            continue
        ok = score >= bar
        passes += ok
        total += score
        print("%s: score=%.3f bar=%.1f breakouts=%d %.2fs %s  [%s]" % (
            cid, score, bar, n_break, elapsed, "PASS" if ok else "FAIL", note))
    print("total DCG=%.3f  passes=%d/%d" % (total, passes, len(CASES)))
    return 0 if passes == len(CASES) else 1


if __name__ == "__main__":
    sys.exit(main())
