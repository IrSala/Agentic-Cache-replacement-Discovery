# One-off analysis scripts (I3)

These scripts produced numbers quoted in the docs. They're kept so those numbers can be checked and rerun, not as maintained tools. The maintained tools are evaluator modules with self-tests:

| Module | What it does |
|---|---|
| `evaluator.run_stats` | builds the run-stats table: every run's full ChampSim counters and its 10M-segment timeline (M1, M5) |
| `evaluator.score_noise` | per-trace error from the window, history and placement, side by side |
| `evaluator.robust_rank` | re-ranks a campaign's behaviors under fitness versions one trace can't carry (E9, S1) |

`docs/score-noise.md` explains all three and their results.

**How to run these:**
- **Where:** from the repository root, after `source env/site.sh`.
- **With what:** the project Python (`.python/bin/python3`) or `.venv/evaluator/bin/python`.
- **On what:** they read `$AFAR_RESULTS` and change nothing there.

## The window and warmup study (2026-12-10; `docs/trace-calibration.md` §5)

`window-study/warmup_logs.py OUT.json` parses the heartbeat logs of every run length (10M + 10M, 20M + 50M, 50M + 200M, 200M + 1B) into one JSON file. The other scripts in `window-study/` read that file, given as their argument.

| Script | What it reports |
|---|---|
| `prefix_scores.py OUT.json` | scores at 50M warmup + N simulated, from the heartbeats of the 50M + 200M runs; it parses the logs itself and writes OUT.json |
| `warmup_frontier.py` | accuracy against cost of each warmup + window option, against the 200M + 1B reference |
| `warmup_cost.py` | wall time per million instructions, warmup against simulation, on the same instructions |
| `warmup_bias.py` | the same trace instructions after a short warmup and after about 1B instructions of history |
| `warmup_pertrace.py` | that comparison per trace, for LRU |
| `warmup_persist.py` | whether history differences shrink over longer stretches of one run |
| `warmup_sampled.py` | several spread windows against one contiguous window |

## The 14 traces (2026-12-10; `docs/future-work-details.md` §4)

| Script | What it reports |
|---|---|
| `trace_profile.py OUT.json` | each trace's LRU memory behavior, the Mockingjay seed's change, and how mj1's behaviors moved it |
| `trace_drivers.py` | each trace's share of the variance of mj1's fitness, and of the gains above the seed |

## The layout study (2026-12-11; `docs/layout-study.md`)

| Script | What it reports |
|---|---|
| `layout_extra.py` | the study's cost and wall time, and LLC MPKI spread beside IPC spread |

## Placement seeds, ranking and the longer run (2026-12-11 and 12; `docs/score-noise.md` results 6 and 7)

| Script | What it reports |
|---|---|
| `seed_ranks.py` | whether each ranking version, scored under one placement seed, orders the four step-2 candidates as the other three seeds do; and their per-trace gains under every seed |
| `validation_segments.py` | where in a 50M + 200M run the seven mj1 candidates tested there gain on Mockingjay: by 50M segment, cumulatively and per trace |

## Load misses (2026-12-11; `docs/score-noise.md`)

| Script | What it reports |
|---|---|
| `load_misses.py` | whether the run-stats table's counters explain IPC where demand MPKI doesn't: cactusADM under four placement seeds, and per trace over mj1's behaviors |

**Not here:** the G10 composition bounds (`docs/future-work-details.md`, G10) were computed inline and have no script yet.
