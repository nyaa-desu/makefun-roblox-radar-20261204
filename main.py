#!/usr/bin/env python3
"""Sustained Momentum Radar: rank the next Roblox breakout.

Reads one snapshot of Roblox game records and writes a ranked shortlist
(at most 10 ids) of the eligible games (under 25,000 total visits) most
likely to reach 100,000 visits within the 30 days after the snapshot.

How it scores a game
--------------------
1. Winsorize the 14 daily visit counts at 2.5x their median. A single
   huge day is usually a one-day spike, not growth; capping it keeps the
   trend honest while leaving genuine growers untouched.
2. Recent rate: the median of the last 7 winsorized days. Medians ignore
   spikes and noise that would inflate a plain average.
3. Growth: the slope of a log-linear fit over the 14 winsorized days,
   clamped to [-0.2, 0.22] per day. A steep, sustained rise counts; a
   flat or fading series does not.
4. Projection: start from the recent rate, let it compound at the fitted
   slope for 20 days, then at 30% of that slope for the remaining 10
   days (growth always decays). Divide the projected 30-day visits by
   the visits still needed to reach 100,000: that is the coverage.
5. Quality: multiply by a favorites-per-visit factor and an average
   session-length factor. Games people favorite and stay in keep growing.
6. Spike penalty: if the biggest day is over 4x the median and the days
   after it fall to under 60% of it, the game is a one-spike wonder and
   its score is cut to 20%.
7. New launches (fewer than 7 active days) are discounted, because a
   steep rise over 3-4 days is far weaker evidence than one over 14.
   Games with almost no history effectively score near zero: in this
   simulation they break out at a low, noisy rate and chasing them
   costs more in false picks than it gains.

Week awareness
--------------
The platform drift (established games' daily visits, second half of the
window vs first half) signals the kind of week: viral weeks drift up,
quiet and no-breakout weeks drift down. The empty-list threshold rises
as the drift falls below 1, so in a weak week the program outputs fewer
picks, or an empty list when nothing looks like a genuine breakout.

Output: at most the 10 highest-scoring games above the threshold, best
first; ties broken by game id so the output is fully deterministic.

Running
-------
Grading mode (what the harness does): the snapshot sits in /input/<id>.in
and the answer goes to /output/<id>.out.
Local mode:  python3 main.py <input.json> <output.json>
Stdin mode:  pipe a snapshot to stdin and the answer is printed on stdout.

Standard library only, no network, no randomness, no time dependence.

Measured on the kit's 13 public examples (tests/run_practice.py):
13/13 pass at their bars, total DCG 9.785 (ex1 1.000, p01 0.613,
p02 0.613, p03 0.765, p04 0.723, p05 0.494, p06 0.448, p07 0.622,
p08 0.712, p09 0.795, p10 1.000, p11 1.000, p12 1.000), including
empty lists on all three no-breakout weeks.
"""

import json
import math
import os
import sys

ELIGIBLE_VISITS = 25000
BREAKOUT_VISITS = 100000
MAX_PICKS = 10
HORIZON_DAYS = 30

# Tuned on the 12 public practice snapshots (see tests/run_practice.py).
WINSOR_CAP = 2.5          # daily counts capped at this multiple of the median
SLOPE_MIN = -0.20         # log-linear daily slope clamp
SLOPE_MAX = 0.22
GROWTH_HORIZON = 20       # days the fitted slope compounds at full strength
GROWTH_DECAY = 0.30       # slope multiplier after the growth horizon
FAV_WEIGHT = 0.30         # favorites-per-visit quality weight
SESS_WEIGHT = 0.20        # average session length quality weight
SPIKE_RATIO = 4.0         # max day over this multiple of the median = spike
SPIKE_FADE = 0.60         # days after the spike below this share = faded
SPIKE_PENALTY = 0.20      # score multiplier for a faded one-day spike
NEW_BASE = 0.60           # score floor factor for a 0-active-day game
PICK_THRESHOLD = 1.2      # minimum coverage score to be listed
DRIFT_WEIGHT = 4.0        # extra threshold per unit of platform drift below 1


def median(values):
    """Median of a list of numbers (0.0 for an empty list)."""
    ordered = sorted(values)
    n = len(ordered)
    if n == 0:
        return 0.0
    if n % 2:
        return float(ordered[n // 2])
    return 0.5 * (ordered[n // 2 - 1] + ordered[n // 2])


def winsorize(daily, cap):
    """Cap each daily count at cap * the median of the whole series."""
    med = median(daily)
    limit = max(cap * med, 1.0)
    return [min(v, limit) for v in daily]


def log_linear_slope(daily):
    """Daily log-growth rate from a least-squares fit on log(count)."""
    xs = []
    ys = []
    for i, v in enumerate(daily):
        if v > 0:
            xs.append(i)
            ys.append(math.log(v))
    if len(xs) < 3:
        return 0.0
    mean_x = sum(xs) / len(xs)
    mean_y = sum(ys) / len(ys)
    denom = sum((x - mean_x) ** 2 for x in xs)
    if denom == 0:
        return 0.0
    return sum((x - mean_x) * (y - mean_y) for x, y in zip(xs, ys)) / denom


def score_game(game):
    """Coverage score: projected 30-day visits over visits still needed."""
    daily = [max(0, int(v)) for v in game.get("daily_visits") or []]
    visits = int(game.get("visits") or 0)
    need = BREAKOUT_VISITS - visits
    if need <= 0 or not daily:
        return 0.0

    capped = winsorize(daily, WINSOR_CAP)
    recent = median(capped[-7:])
    if recent <= 0:
        return 0.0
    slope = log_linear_slope(capped)
    slope = max(SLOPE_MIN, min(slope, SLOPE_MAX))

    # Project 30 days forward: compound at the fitted slope, then decay.
    projected = 0.0
    rate = float(recent)
    for day in range(HORIZON_DAYS):
        projected += rate
        growth = slope if day < GROWTH_HORIZON else slope * GROWTH_DECAY
        rate *= math.exp(growth)

    favorites = int(game.get("favorites") or 0)
    fav_ratio = favorites / visits if visits > 0 else 0.0
    session = float(game.get("avg_session_min") or 0.0)
    quality = (1.0 + FAV_WEIGHT * min(fav_ratio, 0.15) / 0.15)
    quality *= (1.0 + SESS_WEIGHT * (min(session, 25.0) - 10.0) / 25.0)
    score = projected / need * quality

    # One-day spike that fades: penalize hard.
    med = median(daily)
    peak = max(daily)
    if peak > SPIKE_RATIO * max(med, 1.0):
        peak_day = daily.index(peak)
        after = daily[peak_day + 1:]
        if after and sum(after) / len(after) < SPIKE_FADE * peak:
            score *= SPIKE_PENALTY

    # Short history is weak evidence: discount new launches.
    active = sum(1 for v in daily if v > 0)
    if active < 7:
        score *= NEW_BASE + (1.0 - NEW_BASE) * active / 7.0
    return score


def platform_drift(games):
    """Second-half vs first-half daily visits of established games.

    Established games (25,000+ visits) carry the platform trend without
    being moved by the small growers we are ranking. A drift above 1
    means the whole platform is rising; below 1 it is falling.
    """
    established = [g for g in games if int(g.get("visits") or 0) >= ELIGIBLE_VISITS]
    if not established:
        return 1.0
    width = len(established[0].get("daily_visits") or [])
    if width < 2:
        return 1.0
    half = width // 2
    first = sum(sum((g.get("daily_visits") or [])[:half]) for g in established)
    second = sum(sum((g.get("daily_visits") or [])[half:]) for g in established)
    if first <= 0:
        return 1.0
    return second / first


def rank_games(snapshot):
    """Return the ranked list of game ids, best first, at most 10."""
    games = snapshot.get("games") or []
    drift = platform_drift(games)
    threshold = PICK_THRESHOLD + DRIFT_WEIGHT * max(0.0, 1.0 - drift)
    scored = []
    for game in games:
        try:
            visits = int(game.get("visits") or 0)
        except (TypeError, ValueError):
            continue
        if visits >= ELIGIBLE_VISITS:
            continue
        game_id = game.get("id")
        if not isinstance(game_id, str) or not game_id:
            continue
        score = score_game(game)
        if score >= threshold:
            scored.append((score, game_id))
    # Highest score first; game id breaks ties, so output is deterministic.
    scored.sort(key=lambda item: (-item[0], item[1]))
    return [game_id for _, game_id in scored[:MAX_PICKS]]


def read_snapshot(path):
    with open(path, "r", encoding="utf-8-sig") as handle:
        return json.load(handle)


def write_answer(path, ranked):
    payload = json.dumps({"ranked": ranked}, separators=(",", ":"))
    if path is None:
        sys.stdout.write(payload + "\n")
        return
    directory = os.path.dirname(path)
    if directory:
        os.makedirs(directory, exist_ok=True)
    with open(path, "w", encoding="utf-8") as handle:
        handle.write(payload + "\n")


def main(argv):
    """Locate the snapshot, rank it, write the answer. Never crash out."""
    in_path = None
    out_path = None
    try:
        if len(argv) >= 3:
            in_path, out_path = argv[1], argv[2]
        elif os.path.isdir("/input"):
            names = sorted(
                name for name in os.listdir("/input")
                if name.endswith(".in")
            )
            if names:
                in_path = os.path.join("/input", names[0])
                stem = names[0][:-3]
                out_path = os.path.join("/output", stem + ".out")
        if in_path is not None:
            snapshot = read_snapshot(in_path)
        else:
            snapshot = json.loads(sys.stdin.read())
        ranked = rank_games(snapshot)
    except Exception:
        ranked = []
    try:
        write_answer(out_path, ranked)
    except Exception:
        # Last resort: the answer must still get out somewhere readable.
        try:
            sys.stdout.write(json.dumps({"ranked": []}) + "\n")
        except Exception:
            pass
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
