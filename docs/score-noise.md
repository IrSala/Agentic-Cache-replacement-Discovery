# Score noise: how far to trust the search score

**Status:** steps 1 and 2 of the measurement plan are done (2026-12-11 and 12). Step 1 used stored runs only. Step 2 ran four mj1 candidates under three more placement seeds (45 CPU-hours; result 6), then the two that held up at 50M + 200M (30 CPU-hours; result 7). No score or record changed.

**In short:**
- **The search score's error is many times the gains it's asked to rank.** Mockingjay's per-trace speedup over LRU at the search length is off by 3.8 log points on average from the whole trace. Its history moves it by 3.9 points, and placement by 1.5. mj1's best candidate (g15) moved by under 0.6 points on 12 of the 14 traces.
- **Much of that error is shared by a candidate and its parent, but not enough.** Against Mockingjay, the five finalists' per-trace gains moved by 0.4 points on average between the search and validation lengths. Mockingjay's own speedup moved by 2.7. But 0.4 per trace still adds up to about 0.2 for the suite, more than the +0.16% they found, and on cactusADM it's 2.4 points.
- **Placement luck doesn't cancel between the built-in policies.** Under the same seed, two built-ins differ by as much as each differs from LRU.
- **Between Mockingjay and its variants, most of it does, but not enough.** One seed moves Mockingjay's suite speedup over LRU by 0.39 points (SD), and a candidate's gain over Mockingjay by 0.09. That's still ±0.18 on one seed, as large as mj1's +0.16.
- **mj1's gain doesn't survive other seeds.** g15 gained +0.16 under seed 1, the seed mj1 searched under. Under seeds 2–4 it gained +0.12, −0.07 and −0.10, an average of −0.02. Two other mj1 behaviors with smaller, broader gains beat Mockingjay under all four seeds, by +0.07 and +0.15 on average over seeds 2–4.
- **Those two don't hold on a longer run either.** At 50M + 200M they score −0.13 and −0.25 against Mockingjay. All seven mj1 candidates run at that length gain in the first 50M simulated instructions, near the search's window, and lose in every 50M after it. So mj1 has no validated gain, and the window is the score's main limit, ahead of placement.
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
| `evaluator.score_noise` | Per trace and policy: the window, history and placement errors, the same spread between pairs of policies, the finalists' gains at both lengths, and candidates' gains under each placement seed | `$AFAR_RESULTS/analysis/score-noise-v1.json` |
| `evaluator.robust_rank` | Re-ranks a campaign's distinct behaviors under seven fitness versions | `$AFAR_RESULTS/analysis/robust-rank-mj1-v1.json` |

**The run-stats table** has one row per (run directory, trace).
- **What a row holds:**
  - For the L1D, L2C and LLC: hits, misses and merged misses by access type (LOAD, RFO, WRITE, TRANSLATION, PREFETCH), and the average miss latency.
  - DRAM row-buffer hits and misses for reads and writes, and bus congestion.
  - Branch mispredictions.
  - Instructions and cycles at the end of warmup and at each heartbeat after it.
  - Wall time for warmup and for simulation.
- **What's in it:** 8,508 rows (8,312 before step 2), covering every baseline, calibration and evaluation directory under `$AFAR_RESULTS`.
- **Checks:**
  - Each row's IPC matches its record.
  - Its last timeline point matches the raw file's instructions and cycles.
- **Gaps:**
  - **112 rows have no log,** so no segments. They belong to 16 mj1 candidates from generations 8–9, each evaluated across two jobs; each is missing the logs of the 7 traces its first job ran. Their counters and records are complete.
  - **Four calculix rows** have no bus-congestion value. ChampSim wrote null, and the trace barely touches DRAM. They're kept with that field empty.
- **Cost:** building it took about 6 minutes on coe-hpc1, almost all of it waiting on file reads, with 18 CPU-seconds of work.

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
- **Most of the window error cancels.** Between the two lengths the difference moves by 0.4 points per trace on average. Mockingjay's own speedup over LRU moves by 2.7 points between the same two lengths. Two more candidates, run later, moved by 0.50 and 0.27 (section 7).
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

Mockingjay's variants share its sampler, and the sampler is the part of Mockingjay most tied to placement (`docs/layout-study.md`), so they might share its luck. Section 6 tests that.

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
- **The behaviors they prefer are broad:** small gains on 5–7 traces, not one large one. Step 2 ran three of them under other seeds, and two kept their gains (section 6). Neither held at 50M + 200M (section 7).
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

### 6. Placement between Mockingjay and its variants (step 2)

Section 3 showed that each built-in draws its own layout luck. Selection compares a candidate with Mockingjay, so what matters is whether those two share theirs. If they do, one seed could be enough to choose between candidates.

**What ran:** four mj1 candidates at 20M + 50M under placement seeds 2–4, with the layout study's manifests and builds. Their seed-1 runs are mj1's own.

| Candidate | Generation | Why it was chosen | What it changes |
|---|---|---|---|
| g15, `c1e19ac1` | 15 | mj1's best; its lead rested on cactusADM | a sixth way in the sampler, a different victim when every line looks due, and bypass thresholds that vary by set |
| `041c5a4f` | 2 | the top behavior under "drop best" and "trimmed" | a one-entry ghost per set: a line that returns right after its eviction gets half its predicted reuse distance |
| `3705d43b` | 7 | the most traces up (7) | the same ghost with an age limit, and a faster learning step (1/12, not 1/16) |
| `db328232` | 6 | the top behavior under "losses x2" | the same ghost with an age limit |

So the three broad candidates are variants of one idea, and none of them changes the sampler's structure.

**Suite gain over Mockingjay under each seed** (log points). Seed 1 is the one mj1 searched and selected under, so the mean of seeds 2–4 is the unbiased estimate:

| Candidate | Seed 1 | Seed 2 | Seed 3 | Seed 4 | Mean of seeds 2–4 | SD over the 4 seeds | Mean per-trace spread |
|---|---|---|---|---|---|---|---|
| g15 | +0.159 | +0.118 | −0.070 | −0.103 | **−0.019** | 0.132 | 1.05 |
| `db328232` | +0.088 | +0.094 | −0.082 | +0.005 | **+0.006** | 0.083 | 0.51 |
| `041c5a4f` | +0.054 | +0.127 | +0.045 | +0.039 | **+0.070** | 0.041 | 0.39 |
| `3705d43b` | +0.027 | +0.219 | +0.139 | +0.084 | **+0.147** | 0.082 | 0.50 |

**The traces that moved most,** and cactusADM and mcf for the broad two (gain under seeds 1, 2, 3 and 4):

| Trace | g15 | `db328232` | `041c5a4f` | `3705d43b` |
|---|---|---|---|---|
| cactusADM | +3.16, +0.76, −0.99, −0.11 | +1.47, +1.45, +0.37, +0.48 | +0.70, +0.83, +0.71, +0.57 | +0.68, +0.97, +0.61, +0.59 |
| sphinx3 | −0.24, +0.91, +1.94, +0.36 | −0.47, +0.19, +0.01, −0.81 | −0.46, +0.46, +0.03, −0.46 | −0.42, +1.48, +1.51, −0.30 |
| mcf | +0.02, +0.75, −1.06, +0.68 | +0.19, −0.10, −0.04, +0.90 | +0.27, +0.27, +0.13, +0.79 | +0.44, +0.32, +0.11, +0.89 |

**How far one seed moves a suite score** (standard deviation over the four seeds):

| Score | SD |
|---|---|
| Mockingjay's speedup over LRU | 0.386 |
| A candidate's gain over Mockingjay, same seed | 0.090 (0.041 to 0.132) |
| The difference between two candidates, same seed | 0.104 |

**Reading it:**
- **Most of the luck is shared.** Comparing with Mockingjay under the same seed cuts the suite's placement noise about fourfold, from 0.386 to 0.090.
- **It's shared best by candidates close to Mockingjay.**
  - The broad three's per-trace gains spread by 0.39–0.51, about a third of Mockingjay's own 1.50.
  - g15's spread by 1.05. It's the only one that changes the sampler, the part of Mockingjay most tied to placement. One candidate can't show that this is why.
- **What's left is still as large as mj1's gain.** Under one seed, a candidate's suite gain is uncertain by about ±0.18 (two SDs), and mj1's whole gain was +0.16.
- **g15's gain doesn't survive other seeds.**
  - Its cactusADM lead was +3.16 under seed 1 and between −0.99 and +0.76 under the others.
  - Its suite gain was +0.118 under seed 2 and negative under seeds 3 and 4. It averages −0.019 ± 0.069 (standard error) over the three, near where 50M + 200M had already put it (−0.048).
- **That's what selecting on one seed does.** If ten candidates all equaled Mockingjay, the best of them under one seed would show about +0.14 from noise of this size alone, and the best of 24 about +0.18. mj1 had 24 behaviors above the seed, and its best showed +0.159. The estimate assumes independent noise, and related behaviors share some, so it's rough.
- **Two of the broad candidates gained under every seed:** `3705d43b` and `041c5a4f`.
  - Their gains on cactusADM (+0.57 to +0.97) and mcf (+0.11 to +0.89) hold under all four seeds.
  - `3705d43b`'s also leans on sphinx3 under seeds 2 and 3. Without sphinx3, its mean over seeds 2–4 is +0.090, not +0.147.
  - At the search length, that rests on three unbiased seeds: +0.147 ± 0.039 and +0.070 ± 0.028 (standard errors). Neither gain held at 50M + 200M (section 7).
- **Seed 1's fitness ranked the four in exactly the opposite order** to their means over seeds 2–4 (Kendall τ −1). Each of seeds 2–4 agrees better with the other three seeds' means (τ +0.67).
- **"Traces up" and the median under seed 1 got the order right,** "drop best" and "trimmed" partly (τ +0.33), and "losses x2" mostly wrong (−0.67). With four candidates, chosen because these versions liked them, that's a hint and not a test (`scripts/analysis/seed_ranks.py`).

**How many seeds a score needs.** With an SD of 0.09 per seed on a candidate's gain:

| Seeds | Uncertainty on a candidate's suite gain (two SDs) | CPU-hours per candidate at 20M + 50M |
|---|---|---|
| 1 (today) | ±0.18 | about 4 |
| 2 | ±0.13 | about 8 |
| 4 | ±0.09 | about 15 |
| 8 | ±0.06 | about 30 |

- **Four seeds can separate a gain of 0.1 from nothing.** Most candidates are far below the seed, so only the ones near or above the best need the extra seeds. At 3 more seeds each, that's about 11 CPU-hours per contender, against mj1's 107 per generation.
- **The comparison must use the same seeds on both sides.** Against LRU instead of Mockingjay, the noise is four times larger, so the same precision would take about 18 times as many seeds.

**The run:** jobs 185236, 185250 and 185264 (seeds 2, 3 and 4; commit `346a817`), 56 one-CPU tasks each, 18:19–19:50 PST on 2026-12-11. All 168 completed, each record on that commit. They used 45 CPU-hours, and the longest task took 37 minutes. Both compilers of issue 20 in `docs/status.md` built some of the binaries (102 tasks with 11.5.0-17, 66 with 11.5.0-14).

**To repeat it,** submit from `~/AFAR_HPC` on coe-hpc3 (g17), with `TARGETS` set to the four headers in `$AFAR_RESULTS/campaigns/crc2-evolve-mj1/generations/<generation>/candidates/<id>.h`, once per seed:

```bash
sbatch --array=0-55%13 --time=01:30:00 --export=ALL,MANIFEST=crc2-layout-s2-v1 slurm/calibrate_array.sbatch
```

### 7. The two broad candidates at 50M + 200M

`3705d43b` and `041c5a4f` gained over Mockingjay under all four placement seeds at the search length (section 6). This run asks whether those gains hold on a longer run. It used placement seed 1, as the finalists' did.

**Neither gain holds.** Suite gain over Mockingjay, log points:

| Candidate | 20M + 50M, seed 1 | 20M + 50M, mean of seeds 2–4 | 50M + 200M, seed 1 | The same without sphinx3 |
|---|---|---|---|---|
| g15 | +0.159 | −0.019 | **−0.048** | −0.025 |
| `041c5a4f` | +0.054 | +0.070 | **−0.127** | −0.030 |
| `3705d43b` | +0.027 | +0.147 | **−0.254** | +0.012 |

**Where in the run the gain sits.** The same runs, by 50M simulated instructions after the 50M warmup (suite, log points):

| Candidate | First 50M | Second | Third | Fourth |
|---|---|---|---|---|
| g15 | +0.12 | −0.06 | −0.09 | −0.17 |
| g7 | +0.11 | −0.06 | −0.09 | −0.18 |
| g19 | +0.10 | −0.04 | −0.03 | −0.19 |
| g11 | +0.09 | −0.06 | −0.08 | −0.17 |
| g24 | +0.12 | −0.05 | −0.07 | −0.17 |
| `041c5a4f` | +0.09 | −0.14 | −0.20 | −0.23 |
| `3705d43b` | +0.07 | −0.32 | −0.40 | −0.30 |
| `041c5a4f` without sphinx3 | +0.13 | −0.09 | −0.09 | −0.07 |
| `3705d43b` without sphinx3 | +0.14 | −0.03 | −0.07 | −0.01 |

**Reading it:**
- **All seven candidates have the same shape.** Each gains in the first 50M simulated instructions and loses in every 50M after that. Five are near-copies, so that's three independent cases, not seven.
- **The first 50M is close to what the search scored.** The search simulates trace instructions 20M–70M. The first 50M here is 50M–100M.
- **cactusADM shows it most.** Over its first 50M, g15 gains +2.38, `041c5a4f` +1.40 and `3705d43b` +1.15. After 100M simulated, g15 gains about nothing and the other two lose 0.5–0.7.
- **Two explanations fit, and this run can't separate them:**
  - **The search fits its window:** the changes suit those trace instructions and no others.
  - **The changes help while Mockingjay is still learning,** and cost a little once it has learned.
- **sphinx3 carries the two broad candidates' losses.** `3705d43b` loses 3.71 points there and `041c5a4f` loses 1.39. Both send more load misses to memory (3.33 and 3.25 per 1,000 instructions, against Mockingjay's 3.18).
  - This may be partly layout luck. `3705d43b` gained about 1.5 on sphinx3 under seeds 2 and 3, and lost 0.3–0.4 under seeds 1 and 4. Only seed 1 ran at this length.
  - It doesn't change the answer. Without sphinx3, the three candidates land within 0.03 of Mockingjay.
- **More placement seeds at the search length didn't predict this.** Seeds 2–4 put `3705d43b` first of the three, and it came last here. They removed one error and left the window's.
- **"Drop best" under seed 1 was right about all three.** It put g15 at −0.072, `3705d43b` at −0.023 and `041c5a4f` at +0.004: no clear gain anywhere.

So mj1 has no validated gain, and the window is now the score's main limit. A window later in the run would have had the sign right: each of the last three segments puts all seven candidates below Mockingjay. Those segments are part of the run they're checked against, so this is a lead for E1 to test, not a result.

**The run:** job 185505 (commit `f48b417`), 28 one-CPU tasks on `crc2-validate-v1`, 21:44–00:52 PST on 2026-12-11 and 12. All 28 completed. They used 30 CPU-hours (`3705d43b` 15.6, `041c5a4f` 14.7), and the longest task took 3.1 hours. `scripts/analysis/validation_segments.py` prints every number in this section.

## What this changes

- **The score's resolution, not its average error, is the number to improve.**
  - Today's score can't separate Mockingjay-like candidates whose suite scores differ by less than about 0.2 points. The window error on the difference accounts for that much, and one seed's placement luck for about as much again.
  - On cactusADM it can't separate differences below about 2.4 points.
- **The window comes first.** Placement seeds made the search-length score steadier, but not right: the candidate they ranked highest lost the most at 50M + 200M. A score that sees only the early run rewards changes that help early. E1 should find which window predicts the longer run, before any campaign spends CPU on seeds.
- **Contenders need several placement seeds,** once the window is right. Any candidate near or above the best should be rescored under three more seeds, with Mockingjay under the same ones, before it's selected or reported as a gain. That costs about 11 CPU-hours per contender.
- **Validated gains should come from seeds the search didn't use.** Seed 1 picked mj1's candidates, so seed 1 flatters them.
- **A robust fitness is cheap insurance, not a fix.** Dropping the best trace, or doubling losses, would have stopped mj1 from reporting a gain it didn't have, at no cost in simulation. It can't create resolution the score lacks. As an A/B lever it needs E1's agreement data to be judged.
- **Load misses belong in the records and in feedback.** When the evaluator next changes its records (records v2, M1), keep load and RFO misses apart. The table already does, for every stored run.
- **E1's design gets a third reference.** Beside the validation length, the finalists show that most of the window error cancels on differences. E1 should report agreement on differences, candidate minus seed, not only on speedup over LRU. It should also judge the search score by seeds the search didn't use.

## Not measured here

- **Which window predicts 50M + 200M.** E1's question. Its runs give every later window from their heartbeats.
- **Whether the late losses grow over the whole trace.** No candidate has run at 200M + 1B.
- **sphinx3 at 50M + 200M under other seeds.** Mockingjay, g15 and the two broad candidates under seeds 2–4 would take about 7 CPU-hours (0.5–0.6 each), plus manifests for that length.
- **Window agreement beyond these seven candidates:** that's E1 too, about 15–18 CPU-hours per candidate at 50M + 200M per seed.
- **Placement noise at 50M + 200M.** The layout study ran only the search length.
- **What carries over from warmup's fast mode:** E2's open question. History 1B is the largest error on Mockingjay, and it remains unexplained.
- **Miss criticality** (M4). The cactusADM layout effect follows load misses, but whether those misses stall, overlap or merge needs a diagnostic build.
- **The G10 composition bounds:** they still have no committed script (`scripts/analysis/README.md`).
