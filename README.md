# Sustained Momentum Radar

[![make.fun · u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4](https://make.fun/badge/u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4.svg)](https://make.fun/bounty/u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4?utm_source=github&utm_medium=readme&utm_campaign=u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4)
[![rank](https://make.fun/badge/u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4/nyaa-desu/makefun-roblox-radar-20261204/rank.svg)](https://make.fun/bounty/u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4/leaderboard?utm_source=github&utm_medium=readme&utm_campaign=u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4)
[![reward](https://make.fun/badge/u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4/nyaa-desu/makefun-roblox-radar-20261204/reward.svg)](https://make.fun/bounty/u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4?utm_source=github&utm_medium=readme&utm_campaign=u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4)

An offline program for the make.fun competition
**Undervisited Radar: Rank the Next Roblox Breakout**.
It reads one snapshot of Roblox game records and ranks the games under
25,000 total visits most likely to pass 100,000 visits within the next
30 days — the ones genuinely on the way up, not the ones carried by a
single spike.

## How it scores

Each eligible game gets a coverage score: its projected visits over the
next 30 days divided by the visits it still needs to reach 100,000.

- **Winsorized trend.** Daily visits are capped at 2.5x their median,
  so one huge day cannot masquerade as growth.
- **Recent rate.** The median of the last 7 (winsorized) days — robust
  to spikes and noise.
- **Growth.** A log-linear slope over the 14 days, clamped to
  [-0.20, +0.22] per day. The rate compounds at that slope for 20 days,
  then at 30% of it: growth always decays.
- **Quality.** A favorites-per-visit factor and an average
  session-length factor: games people favorite and stay in keep growing.
- **Spike penalty.** If the biggest day is over 4x the median and the
  days after it fall below 60% of it, the score is cut to 20%.
- **New launches discounted.** Fewer than 7 active days is weak
  evidence; a steep rise over 3–4 days counts for less than one over 14.
- **Week awareness.** The platform drift (established games' daily
  visits, second half vs first half of the window) raises the
  empty-list threshold in weak weeks, so in a week where nothing is
  genuinely breaking out the program outputs fewer picks — or an empty
  list.

Only games scoring at or above the threshold are listed, best first,
at most 10. Ties break by game id, so the output is fully deterministic.

## Running it

Grading mode (as the harness runs it): the snapshot is mounted at
`/input/<id>.in` and the answer is written to `/output/<id>.out`.

```sh
python3 -P -s main.py
```

Local mode:

```sh
python3 main.py snapshot.json answer.json
```

Or pipe a snapshot to stdin and read the answer on stdout:

```sh
python3 main.py < snapshot.json
```

Python 3.13, standard library only, no network access, no randomness.
Runs in ~0.05 s on a 300-game snapshot (cap: 2 s). Any unexpected
input still produces a valid answer file (possibly an empty list)
instead of crashing.

## Local evaluation

`tests/run_practice.py` grades `main.py` on the kit's 13 public
examples with the kit's own reference checker. Measured result:
**13/13 pass, total DCG 9.785** (ex1 1.000, p01 0.613, p02 0.613,
p03 0.765, p04 0.723, p05 0.494, p06 0.448, p07 0.622, p08 0.712,
p09 0.795, p10 1.000, p11 1.000, p12 1.000) — including empty lists
on all three no-breakout weeks. `tests/synthetic.py`
checks the behaviour on hand-built snapshots (sustained grower vs
one-day spike vs flat game, viral week, no-breakout week) and
determinism.

## Files

- `main.py` — the program.
- `tests/run_practice.py` — practice grader.
- `tests/synthetic.py` — synthetic behaviour checks.
- `.makefun/owner.json` — payout wallet claim file.

## License

MIT. See [LICENSE](LICENSE).
