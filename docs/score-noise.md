# Score noise: how far to trust the search score

**Status:** step 1 of the measurement plan, done 2026-12-11 from stored runs. Nothing was simulated, and no score or record changed. Step 2, a run of four mj1 candidates under three more placement seeds, is prepared below and waits for approval.

**In short:**
- **The search score's error is many times the gains it's asked to rank.** Mockingjay's per-trace speedup over LRU at the search length is off by 3.8 log points on average from the whole trace. Its history moves it by 3.9 points, and placement by 1.5. mj1's best candidate (g15) moved by under 0.6 points on 12 of the 14 traces.
- **Much of that error is shared by a candidate and its parent, but not enough.** Against Mockingjay, the five finalists' per-trace gains moved by 0.4 points on average between the search and validation lengths. Mockingjay's own speedup moved by 2.7. But 0.4 per trace still adds up to about 0.2 for the suite, more than the +0.16% they found, and on cactusADM it's 2.4 points.
- **Placement luck doesn't cancel between the built-in policies.** Under the same seed, two built-ins differ by as much as each differs from LRU. Whether it cancels between Mockingjay and its own variants is what step 2 measures.
- **A fitness that one trace can't carry would have declined mj1's gain.** If each behavior's best trace is dropped, one of 192 behaviors stays above the seed, by +0.004 points, and the finalists fall to −0.07 to −0.08, the side they landed on at 50M + 200M.
- **Load misses explain IPC where demand MPKI doesn't.** The records add LLC load and RFO misses together, but stores rarely stall the core. Load misses alone explain gcc's IPC differences across mj1's behaviors with R² 0.74 against 0.40, and milc's with 0.57 against 0.26. They also track the layout effect on cactusADM. Across the four seeds, Mockingjay's IPC follows its load misses in reverse order, while its demand MPKI barely moves.

## Why

The baseline campaign `crc2-evolve-mj1` found +0.160% over its Mockingjay seed at the search length, 20M warmup + 50M simulated instructions. At the validation length, 50M + 200M, its five best behaviors scored 0.04–0.05% below Mockingjay (`docs/status.md`). Since then, three separate sources of error have been measured:
- **the window:** how much of each trace the score sees (`docs/trace-calibration.md` §5)
- **history:** what the simulation ran before the scored instructions (same place)
- **page placement** (`docs/layout-study.md`)

Each was reported in its own terms. This step puts them on one scale, per trace, and asks the questions selection depends on: how large each is next to the gains a campaign finds, and how much of each cancels when a candidate is compared with its parent.

It also builds the measurement base the next steps need: every run's full counters and 10M-segment timeline in one table (M1, M5), and a re-ranking tool for fitness versions (E9, S1).

## What was built

Three evaluator modules, standard library only, each with a self-test in `make evaluator-selftest`. `make measure-offline` runs all three.

| Module | What it does | Output |
|---|---|---|
| `evaluator.run_stats` | Reads every run's ChampSim statistics (`raw/<trace>.champsim.json`) and log (`raw/<trace>.log`) into one table. `--show DIR` prints one run directory; `--compare A B` gives A's speedup over B per trace and per 10M segment | `$AFAR_RESULTS/analysis/run-stats-v1.jsonl` |
| `evaluator.score_noise` | Per trace and policy: the window, history and placement errors, the same spread between pairs of policies, and the finalists' gains at both lengths | `$AFAR_RESULTS/analysis/score-noise-v1.json` |
| `evaluator.robust_rank` | Re-ranks a campaign's distinct behaviors under seven fitness versions | `$AFAR_RESULTS/analysis/robust-rank-mj1-v1.json` |

**The run-stats table** has one row per (run directory, trace).
- **What a row holds:**
  - For the L1D, L2C and LLC: hits, misses and merged misses by access type (LOAD, RFO, WRITE, TRANSLATION, PREFETCH), and the average miss latency.
  - DRAM row-buffer hits and misses for reads and writes, and bus congestion.
  - Branch mispredictions.
  - Instructions and cycles at the end of warmup and at each heartbeat after it.
  - Wall time for warmup and for simulation.
- **What's in it:** 8,312 rows, covering every baseline, calibration and evaluation directory under `$AFAR_RESULTS`.
- **Checks:**
  - Each row's IPC matches its record.
  - Its last timeline point matches the raw file's instructions and cycles.
- **Gaps:**
  - **112 rows have no log,** so no segments. They belong to 16 mj1 candidates from generations 8–9, each evaluated across two jobs; each is missing the logs of the 7 traces its first job ran. Their counters and records are complete.
  - **Four calculix rows** have no bus-congestion value. ChampSim wrote null, and the trace barely touches DRAM. They're kept with that field empty.
- **Cost:** building it took 5.8 minutes on coe-hpc1, almost all of it waiting on file reads, with 18 CPU-seconds of work.

**Units.** Errors are in log points, 100 × ln(IPC_policy / IPC_LRU), with LRU from the same runs.
- **For small changes,** a log point is about a percent.
- **A difference of log points is relative:** +2 means the speedup ratio is overstated by about 2%, whatever its size.
- **Plain percent speedups** appear only where marked.

**The sources:**

| Source | Compares | Runs |
|---|---|---|
| Window (search) | 20M + 50M against the whole trace (200M + 1B) | `crc2-cal-L2-v1` and the mj1 seed; `crc2-final-v1` |
| Window (validation) | 50M + 200M against the whole trace | `crc2-cal-ref-v1` and `crc2-validate-v1`; `crc2-final-v1` |
| History 50 | trace instructions 50M–70M after 20M of warmup, against after 50M | the search runs' last 20M; the validation runs' first 20M |
| History 1B | the same instructions after 20M of warmup, against after about 1B of history | the 200M + 1B runs' second pass over the trace, run positions 1050M–1070M |
| Placement | max − min over placement seeds 1–4 | the layout study, 20M + 50M |

Window and history are signed: positive means the search-length run overstates the speedup.

## Results

### 1. The error budget per trace

Mockingjay, the seed every Mockingjay-like candidate is compared with:

| Trace | Speedup at search length | Window (search) | Window (validation) | History 50 | History 1B | Placement | g15 vs seed, search | g15 vs Mockingjay, validation |
|---|---|---|---|---|---|---|---|---|
| GemsFDTD | +15.63% | +5.36 | +12.19 | +6.84 | −1.30 | 0.97 | −1.19% | −0.13% |
| astar | −0.34% | −6.81 | −1.03 | −0.03 | +2.67 | 0.63 | +0.48% | +0.34% |
| bzip2 | +1.22% | −1.92 | −1.51 | −0.16 | −0.44 | 0.61 | +0.00% | −0.05% |
| cactusADM | +9.56% | −15.64 | −5.75 | −0.92 | −16.89 | 5.72 | +3.21% | +0.77% |
| gcc | +2.80% | −2.21 | −1.36 | +0.09 | −9.25 | 1.37 | +0.34% | −0.31% |
| leslie3d | +4.26% | −2.55 | −2.56 | +0.14 | −5.57 | 0.88 | −0.22% | −0.10% |
| libquantum | +9.79% | −0.79 | −0.37 | +0.02 | +0.31 | 0.26 | −0.11% | −0.40% |
| mcf | +32.06% | +0.49 | +0.74 | +0.03 | −0.56 | 1.53 | +0.02% | −0.15% |
| milc | +1.47% | −1.07 | −0.49 | −0.63 | −0.34 | 0.33 | −0.02% | −0.18% |
| omnetpp | +3.68% | −1.82 | −1.64 | −0.12 | −1.04 | 0.62 | −0.18% | −0.15% |
| soplex | +13.13% | −9.28 | −1.98 | −0.22 | −13.59 | 1.21 | +0.57% | +0.22% |
| sphinx3 | +93.86% | +2.28 | +0.94 | −0.49 | −1.03 | 5.90 | −0.24% | −0.34% |
| xalancbmk | +3.30% | −2.43 | −1.59 | +0.46 | +1.58 | 0.79 | −0.33% | −0.17% |
| zeusmp | −0.01% | +0.53 | −2.02 | +0.04 | −0.20 | 0.13 | −0.05% | −0.02% |
| **Mean of absolute values** | | **3.80** | **2.44** | **0.73** | **3.91** | **1.50** | | |

The same means for the built-ins:

| Policy | Window (search) | Window (validation) | History 50 | History 1B | Placement |
|---|---|---|---|---|---|
| SRRIP | 7.55 | 4.37 | 0.11 | 2.52 | 0.51 |
| DRRIP | 1.40 | 1.74 | 0.13 | 0.84 | 0.27 |
| SHiP | 1.36 | 1.38 | 0.29 | 0.33 | 0.41 |
| Mockingjay | 3.80 | 2.44 | 0.73 | 3.91 | 1.50 |

**Reading it:**
- **Mockingjay is the noisiest policy on every source except the window, where SRRIP's is larger.**
  - SRRIP's window error comes mostly from gcc. ChampSim's built-in SRRIP inserts at distant priority (`docs/trace-calibration.md` §4). Over the whole trace it runs 30% behind LRU on gcc, while at the search length it runs 8% ahead.
  - `run_stats --compare` puts the collapse in trace instructions 300M to the end of the trace, where it runs 41–55% behind LRU in every 100M. When the run wraps back to the trace's start, it's ahead again.
- **Mockingjay's history error concentrates on four traces:** cactusADM, soplex, gcc and leslie3d.
  - On each, a short history understates its speedup by 5.6–16.9 points. Mockingjay learns reuse distances as it runs, so a short history likely leaves it under-trained.
  - cactusADM and soplex also carry its largest window errors.
  - cactusADM, gcc and soplex are also where mj1's gains over the seed shrank most at the validation length (section 2).
- **Placement is the smallest of the three large sources on average, but not on every trace.**
  - On sphinx3 it's Mockingjay's largest source.
  - On cactusADM it's about a third of the window and history errors.
- **Wherever g15 gained, its gain was smaller than each of the three large sources:** window, long history and placement. Its largest, +3.2% on cactusADM, is below the placement spread there (5.7) and far below the window and history errors.

**Suite level** (14-trace geomean speedup over LRU in percent; errors in log points):

| Policy | Search | Validation | Whole trace | Window (search) | Window (validation) | Placement |
|---|---|---|---|---|---|---|
| SRRIP | +3.64% | +5.15% | +3.09% | +0.53 | +1.98 | 0.18 |
| DRRIP | +4.32% | +5.73% | +5.09% | −0.73 | +0.61 | 0.09 |
| SHiP | +5.23% | +5.95% | +5.72% | −0.46 | +0.22 | 0.25 |
| Mockingjay | +11.74% | +14.12% | +14.64% | −2.56 | −0.46 | 0.91 |

g15 against its seed: +0.160% at the search length, −0.048% at 50M + 200M.

### 2. Errors on the difference between a candidate and its parent

The errors in section 1 are on speedup over LRU. Selection compares a candidate with its parent, and an error the two share cancels. The one direct measure is mj1's five finalists (job 164531), each run at both lengths. The table gives each finalist's gain over Mockingjay at the search length minus its gain at 50M + 200M:

| Trace | g15 | g7 | g19 | g11 | g24 |
|---|---|---|---|---|---|
| GemsFDTD | −1.07 | −1.07 | −0.93 | −1.08 | −1.07 |
| cactusADM | +2.40 | +2.40 | +2.39 | +2.42 | +2.41 |
| gcc | +0.65 | +0.65 | +0.53 | +0.65 | +0.70 |
| soplex | +0.35 | +0.36 | +0.33 | +0.28 | +0.21 |
| libquantum | +0.29 | +0.29 | +0.30 | +0.29 | +0.29 |
| the other nine | within ±0.17 | | | | |
| **Mean of absolute values** | **0.41** | **0.41** | **0.36** | **0.38** | **0.39** |
| Suite, search | +0.159 | +0.159 | +0.157 | +0.152 | +0.151 |
| Suite, 50M + 200M | −0.048 | −0.049 | −0.037 | −0.049 | −0.039 |

**Reading it:**
- **Most of the window error cancels.** Between the two lengths the difference moves by 0.4 points per trace on average. Mockingjay's own speedup over LRU moves by 2.7 points between the same two lengths.
- **What's left is still larger than the gains,** and it concentrates where Mockingjay is least trained. cactusADM alone moves by 2.4 points, and the suite by about 0.2, more than the +0.16 found.
- **The five finalists move together,** trace by trace. They change Mockingjay in nearly the same way (`docs/status.md`), so they're one data point, not five.
- **`run_stats --compare` shows where g15's cactusADM gain lives.**
  - At the search length, it grows through the run: +0.8% in the first 10M segment, +7.0% in the fourth.
  - At 50M + 200M, it's +2.4% in the first 50M and about 0 after.
  - So it's tied to trace instructions roughly 30M–110M, as `docs/trace-calibration.md` §5 found.

### 3. Placement between policies

The layout study measured each policy against LRU under four seeds. If a candidate and its parent shared a seed's luck, it would cancel when they're compared directly. Between the built-ins, it doesn't (mean per-trace spread over the four seeds, log points):

| Pair, same seed | Spread of the pair | Each against LRU |
|---|---|---|
| DRRIP vs SHiP | 0.45 | 0.27, 0.41 |
| SRRIP vs DRRIP | 0.59 | 0.51, 0.27 |
| SRRIP vs SHiP | 0.68 | 0.51, 0.41 |
| DRRIP vs Mockingjay | 1.42 | 0.27, 1.50 |
| SHiP vs Mockingjay | 1.46 | 0.41, 1.50 |
| SRRIP vs Mockingjay | 1.71 | 0.51, 1.50 |

**Reading it:**
- **Every pair spreads at least as much as either policy does against LRU.**
- **That includes SRRIP against DRRIP,** and DRRIP is SRRIP plus set dueling.
- **So each policy draws its own layout luck.**

Mockingjay's variants share its sampler, and the sampler is the part of Mockingjay most tied to placement (`docs/layout-study.md`), so they might share its luck. That is untested, and it decides how many seeds a score needs (step 2 below).

### 4. Robust rankings (E9, S1)

`robust_rank` groups mj1's fully scored candidates by identical cycles, giving 192 behaviors besides the seed. Each behavior's per-trace gain over the seed is g_t, in log points. Today's fitness ranks behaviors as the mean of g_t does.

| Version | Score | Behaviors above the seed | Kendall τ with today's | Top behavior |
|---|---|---|---|---|
| mean (today's) | mean g_t | 24 | 1.000 | g15: +0.159, 4 traces up |
| drop best | mean after dropping the largest g_t | 1 | 0.953 | `041c5a4f` (g2): +0.004; mean +0.054, 6 traces up |
| trimmed | mean after dropping the largest and smallest | 21 | 0.920 | `041c5a4f` (g2): +0.059 |
| median | median g_t | 14 | 0.817 | `2893f2e9` (g19): +0.157; mean −0.377 |
| losses x2 | mean, with losses counted twice | 1 | 0.971 | `db328232` (g6): +0.017; mean +0.088, 5 traces up |
| traces up (S1) | traces gaining more than 0.1, ties by the mean | – | 0.656 | `3705d43b` (g7): 7 traces up; mean +0.027 |
| weighted | mean weighted by 1/s², s = Mockingjay's placement spread on the trace | 36 | 0.495 | `19e7d0c3` (g21); mean −0.293 |

The finalists under each version:

| Version | g15 | g7 | g19 | g11 | g24 |
|---|---|---|---|---|---|
| mean | 1st, +0.159 | 2nd, +0.159 | 3rd, +0.157 | 4th, +0.152 | 5th, +0.151 |
| drop best | 18th, −0.072 | 19th, −0.072 | 20th, −0.075 | 23rd, −0.080 | 24th, −0.081 |
| trimmed | 9th, +0.022 | 10th, +0.021 | 22nd, −0.000 | 16th, +0.013 | 17th, +0.012 |
| losses x2 | 3rd, −0.008 | 4th, −0.008 | 2nd, −0.006 | 6th, −0.018 | 8th, −0.024 |

**Reading it:**
- **Two versions agree with the validation run.**
  - Dropping each behavior's best trace, or counting losses twice, puts every finalist below the seed. That's the side all five landed on at 50M + 200M.
  - Both also say mj1 found no behavior clearly above its seed: the best is +0.004 and +0.017 points.
- **The top of the ranking is where the versions differ.** Overall they agree with today's ranking (τ 0.92–0.97 for drop best, trimmed and losses x2).
- **The behaviors they prefer are broad:** small gains on 5–7 traces, not one large one. Whether those survive a longer run or other seeds is unknown. So step 2 includes three of them.
- **Two versions don't work as built:**
  - **Weighting by 1/s²** lets the three quietest traces decide: its favorites lose 0.3–1.5 points on average.
  - **The median** favors a behavior that loses 0.38 on average.
- **This is evidence on six points**, the seed and five near-identical finalists. It shows that a robust version avoids today's mistake. It doesn't show that it ranks well in general, which is E1's question.

### 5. What the new counters explain (M1)

The records keep the LLC's demand MPKI, LOAD plus RFO misses (reads for ownership, from stores). The table keeps them apart, along with miss latency and writebacks. Across mj1's 193 behaviors, each behavior's change in IPC over the seed was fitted against its change in each counter, per trace (least squares; `scripts/analysis/load_misses.py`). The table gives R²:

| Trace | Demand MPKI | Load misses | Load and RFO misses | Plus miss latency and writebacks |
|---|---|---|---|---|
| gcc | 0.40 | 0.74 | 0.77 | 0.89 |
| milc | 0.26 | 0.57 | 0.59 | 0.73 |
| astar | 0.77 | 0.99 | 0.99 | 1.00 |
| cactusADM | 0.82 | 0.89 | 0.92 | 0.93 |
| libquantum | 0.89 | 0.89 | 0.90 | 0.97 |
| the other eight | 0.94–0.99 | 0.94–0.99 | | |

(zeusmp is left out: some behaviors have no RFO misses on it.)

**Placement, on cactusADM.** The layout study found that Mockingjay's IPC there moves more than its miss rate. Under the four seeds:

| Seed | IPC | Demand MPKI | Load misses per 1,000 instructions | RFO misses per 1,000 instructions | LLC miss latency | Bus congestion |
|---|---|---|---|---|---|---|
| 2 | 1.104 | 6.76 | 4.95 | 1.81 | 192.1 | 11.4 |
| 1 | 1.126 | 6.56 | 4.81 | 1.75 | 192.4 | 10.6 |
| 3 | 1.153 | 6.59 | 4.68 | 1.91 | 195.7 | 10.2 |
| 4 | 1.170 | 6.56 | 4.63 | 1.93 | 197.6 | 8.7 |

**Reading it:**
- **IPC follows load misses exactly in reverse order across the four seeds.**
  - RFO misses move the other way, so demand MPKI hides the change.
  - Miss latency doesn't explain it either: it rises as IPC rises.
- **The record's demand MPKI is the wrong miss count to explain IPC with.** Loads stall the core and stores mostly don't. So a candidate that trades load misses for store misses looks neutral on MPKI and still changes IPC.
- **What a report should use instead:** load misses, kept separately. That suits F1's per-trace report, and any MPKI shown to the model.

## What this changes

- **The score's resolution, not its average error, is the number to improve.**
  - Today's score can't separate Mockingjay-like candidates whose suite scores differ by less than about 0.2 points. That's the window error on the difference alone, before placement.
  - On cactusADM it can't separate differences below about 2.4 points.
- **A robust fitness is cheap insurance, not a fix.** Dropping the best trace, or doubling losses, would have stopped mj1 from reporting a gain it didn't have, at no cost in simulation. It can't create resolution the score lacks. As an A/B lever it needs E1's agreement data to be judged.
- **Load misses belong in the records and in feedback.** When the evaluator next changes its records (records v2, M1), keep load and RFO misses apart. The table already does, for every stored run.
- **E1's design gets a third reference.** Beside the validation length, the finalists show that most of the window error cancels on differences. E1 should report agreement on differences, candidate minus seed, not only on speedup over LRU.

## Step 2, prepared: four mj1 candidates under placement seeds 2–4

**Question:** does layout luck cancel between Mockingjay and its variants? If a variant's gain over Mockingjay barely moves across seeds, one seed is enough to choose between candidates, and seeds matter only for quoting a speedup. If it moves as much as Mockingjay's own speedup does, every score needs several seeds, and E1's cost multiplies with them.

**Candidates.** g15, and the three broad behaviors the robust versions prefer:

| Candidate | Generation | Why |
|---|---|---|
| `c1e19ac19bf9b4fa` | 15 | mj1's best; its lead rests on cactusADM (+3.2% under seed 1) |
| `041c5a4fd8196bdc` | 2 | the top behavior under "drop best" and "trimmed"; 6 traces up |
| `3705d43bf4e28d28` | 7 | the most traces up (7) among behaviors above the seed |
| `db328232a1f1feaf` | 6 | the top behavior under "losses x2"; 5 traces up |

Their headers are `$AFAR_RESULTS/campaigns/crc2-evolve-mj1/generations/<generation>/candidates/<id>.h`. Each one's sha256 starts with its id.

**How:** the layout study's manifests and prebuilt trees (`crc2-layout-s{2,3,4}-v1`), unscored, with `slurm/calibrate_array.sbatch`.
- **Where results land:** `calibration/crc2-layout-s<n>-v1/<id>/`, beside Mockingjay's.
- **Tasks:** 56 one-CPU tasks per seed (4 candidates × 14 traces), 168 in all.

**Cost:**
- **Per candidate and seed:** 4.2–4.3 CPU-hours, from these candidates' seed-1 evaluations. Mockingjay took 3.7–4.0 under seeds 2–4.
- **In all:** about 50 CPU-hours.
- **Task length:** the longest task took 40 minutes under seed 1.
- **Concurrency:** at most 13 tasks per array, 39 at once, as in the layout study.

**Commands.** Run these only once approved, and after committing. Submit from `~/AFAR_HPC` on coe-hpc3 (g17):

```bash
cd ~/AFAR_HPC && source env/site.sh && C=$AFAR_RESULTS/campaigns/crc2-evolve-mj1/generations && export TARGETS="$C/15/candidates/c1e19ac19bf9b4fa.h $C/2/candidates/041c5a4fd8196bdc.h $C/7/candidates/3705d43bf4e28d28.h $C/6/candidates/db328232a1f1feaf.h"
```
```bash
sbatch --array=0-55%13 --time=01:30:00 --export=ALL,MANIFEST=crc2-layout-s2-v1 slurm/calibrate_array.sbatch
```
```bash
sbatch --array=0-55%13 --time=01:30:00 --export=ALL,MANIFEST=crc2-layout-s3-v1 slurm/calibrate_array.sbatch
```
```bash
sbatch --array=0-55%13 --time=01:30:00 --export=ALL,MANIFEST=crc2-layout-s4-v1 slurm/calibrate_array.sbatch
```

**Then:** `make measure-offline` rebuilds the table and the reports. `score_noise` finds the new directories by themselves and adds a section with:
- each candidate's gain over Mockingjay under each seed
- its mean per-trace spread
- its three most-moved traces

**How to read it:**
- **The yardstick** is Mockingjay's own spread against LRU, 1.50 on average and 5.72 on cactusADM.
- **A variant spread well below that** means shared luck.
- **A spread near it** means independent luck.
- **Two further answers:**
  - whether g15's cactusADM lead holds under other seeds
  - whether the broad behaviors' small gains keep their sign

## Not measured here

- **Placement on differences between Mockingjay variants:** that's step 2.
- **Window agreement beyond the five finalists:** that's E1, about 18 CPU-hours per candidate at 50M + 200M per seed.
- **What carries over from warmup's fast mode:** E2's open question. History 1B is the largest error on Mockingjay, and it remains unexplained.
- **Miss criticality** (M4). The cactusADM layout effect follows load misses, but whether those misses stall, overlap or merge needs a diagnostic build.
- **The G10 composition bounds:** they still have no committed script (`scripts/analysis/README.md`).
