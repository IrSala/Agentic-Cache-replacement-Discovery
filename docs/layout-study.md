# Layout study: how page placement moves IPC (E3, first step)

**Status:** ran on 2026-12-11 (jobs 184714–184716, commit `0e22536`). All 210 tasks completed. The results are below, and the full report is in `$AFAR_RESULTS/calibration/layout-study-v1.json`.

**In short:**
- **Rankings hold.** Under all four layouts, the order of the five policies is the same.
- **Mockingjay's gain doesn't.** Its 14-trace speedup ranges from 11.11% to 12.13%, about six times mj1's whole +0.16% gain. On cactusADM, its speedup ranges from +7.1% to +13.4%. The built-ins move far less.
- **Longer runs help only slowly.** The mean per-trace speedup spread falls from 0.92% at 10M simulated to 0.67% at 50M.
- **Layout doesn't explain the large warmup-history differences.** On GemsFDTD, history moves LRU's IPC by 11.75%, and four layouts move it by 0.22%. The history effect comes from something else that warmup leaves behind.

## Purpose

This study asks how much a policy's IPC, and its speedup over LRU, change when only the placement of pages in physical memory changes. It answers per trace and per policy, at the search length (20M + 50M), for LRU, SRRIP, DRRIP, SHiP and Mockingjay.

It also puts the layout effect beside warmup's history effect (`docs/trace-calibration.md` §5), to see whether the two are the same size.

## Background

**Pages and placement:**
- **How addresses are mapped.** Programs use virtual addresses, in 4 KB pages. The traces hold only virtual addresses, so ChampSim plays the operating system and gives each virtual page a physical one.
- **How ChampSim picks a physical page.** It hands each new virtual page the next physical page from a list. It shuffles that list once at startup, with the seed `virtual_memory.randomization` (1 in `configs/champsim/baseline.json`; `external/ChampSim/src/vmem.cc:73`). Nothing else in the simulator uses the seed.
- **Why this matters for the LLC.** The LLC is physically indexed. Address bits 6–16 pick its set, and bits 12–16 come from the physical page. So the 2048 sets form 32 groups of 64 (colours), and a page's placement picks which colour its 64 lines use. Each colour holds 16 pages' worth of lines. When more than 16 pages in use at once share a colour, they conflict, however empty the rest of the LLC is.
- **The L2 is physically indexed too.** Its 1024 sets use bits 6–15, so placement also changes which accesses the L2 passes down to the LLC. The L1D's 64 sets use only bits 6–11, inside the page.
- **And DRAM.** Higher address bits pick each line's DRAM channel, bank and row, so placement also changes how long misses take.
- **Why it matters for a real machine.** An operating system's placement varies from run to run, so a real result is an average over many layouts.

**What we knew before this study** (`docs/trace-calibration.md` §5):
- **History changes results.** The same trace instructions give different results depending on what came earlier in the same run. Trace instructions 50M–70M of GemsFDTD run 11.8% faster under LRU after 20M of warmup than after 50M, and leslie3d 8.0%.
- **The differences persist.** They last for 100M instructions and more. 88–97% of the difference remains when 14 windows of 10M are averaged into one.
- **Placement was the suspected cause, untested.** ChampSim places a page when it is first touched, so the order of first touches decides the layout, and warmup's timing changes that order. This study rules it out for the large cases (result 5).

**What the literature says:**
- **Layout biases results.** Memory layout biases performance comparisons ([Mytkowicz et al., ASPLOS 2009](https://huang.isis.vanderbilt.edu/cs8395/readings/producing-wrong-data.pdf)). The remedy is to randomize the layout and repeat the runs ([STABILIZER, ASPLOS 2013](https://people.cs.umass.edu/~emery/pubs/stabilizer-asplos13.pdf)).
- **Placement matters for physically indexed caches.** Page placement changes conflict misses in such caches ([Kessler & Hill, TOCS 1992](https://ftp.cs.wisc.edu/markhill/Papers/tocs92_coloring.pdf)).
- **Replacement papers ignore it.** The replacement-policy papers we found each use one layout.

## Design

**One thing varies:** the placement seed. Seeds 2, 3 and 4 are copies of the stock configuration that differ in that one line (`configs/champsim/baseline-placement-seed{2,3,4}.json`). Seed 1 is the stock configuration. Its runs already existed and were reused.

| | Seed 1 (existing runs) | Seeds 2–4 (this study) |
|---|---|---|
| Manifest | `crc2-cal-L2-v1` (built-ins) and `crc2-evolve-v1` (Mockingjay) | `crc2-layout-s{2,3,4}-v1` |
| Configuration | `configs/champsim/baseline.json` | `configs/champsim/baseline-placement-seed{n}.json` |
| Traces, length | the 14 of `crc2-evolve-v1`, 20M + 50M | the same |
| Results under `$AFAR_RESULTS` | `calibration/crc2-cal-L2-v1/builtin-<policy>/`, `evaluations/crc2-evolve-v1/champsim_ipc/89b4e98155c5361e/` | `calibration/crc2-layout-s{n}-v1/builtin-<policy>/` and `.../89b4e98155c5361e/` |

**The policies:**
- **LRU, SRRIP, DRRIP and SHiP** are ChampSim's built-ins. SRRIP's built-in sees no fills (`docs/status.md`, issue 19).
- **Mockingjay** is `seeds/mockingjay.h`, the mj1 seed. It is the same code as `ports/mockingjay/mockingjay-fixed.h`.

All runs are unscored, through `slurm/calibrate_array.sbatch`.

**Why seeds alone:**
- **A seed redraws every page.** Changing where warmup ends shares most of the layout between runs, because every page touched before the earlier boundary lands in the same place. It also mixes in warmup's other effects.
- **The study doesn't patch ChampSim.** A patch that places pages independently of timing was the other option. Result 5 shows it isn't needed to answer the history question.

**Reused for comparison:**
- **The history pair.** Trace 50M–70M after 50M of warmup: `crc2-cal-ref-v1`, and `crc2-validate-v1`'s Mockingjay (`mockingjay-fixed.h`).
- **Shorter lengths.** The heartbeats give 10M–40M simulated at no cost, because a shorter run is the prefix of a longer one (`docs/trace-calibration.md` §5).

## What changed in the evaluator

**The change:**
- **Before:** manifests always named `champsim.base_config`, but builds always used `configs/champsim/baseline.json`.
- **Now:** builds use the manifest's base configuration, and the prebuilt tree is keyed by it (`evaluator/champsim_build.py`, `evaluator/prebuilt.py`, `evaluator/policies/champsim_ipc.py`).

**Nothing changes for scoring manifests,** because every one names `baseline.json`:
- **The prebuilt key is unchanged:** `make evaluate-selftest` reused `410cee6-gcc12.2.0-a7262280`.
- **The self-tests pass.**

## Checks done before submission (coe-hpc1, 2026-12-11)

- **Self-tests:** `python -m evaluator.layout_study --selftest`, `make evaluator-selftest` and `make evaluate-selftest` pass.
- **The seed takes effect** (`python -m evaluator.layout_study --smoke`, also `make layout-smoke`).
  - LRU was built with seed 1 and with seed 2, and the generated code passes each seed to `VirtualMemory`.
  - On `astar_163B` at 1M + 2M, the runs took 2,969,745 and 2,967,340 cycles.
- **The analysis reproduces §5.** `--analyze` on the existing seed-1 logs gives the history differences of the window study: LRU on GemsFDTD 11.75%, on leslie3d 8.01%.

## How it was run

1. **Committed first** as `0e22536`, so the records name a commit that holds the manifests and configurations.
2. **On coe-hpc3 (g17), all three arrays at once,** without the planned canary task:

   ```bash
   export TARGETS="builtin:lru builtin:srrip builtin:drrip builtin:ship seeds/mockingjay.h"
   sbatch --array=0-69%13 --time=02:30:00 --export=ALL,MANIFEST=crc2-layout-s2-v1 slurm/calibrate_array.sbatch
   sbatch --array=0-69%13 --time=02:30:00 --export=ALL,MANIFEST=crc2-layout-s3-v1 slurm/calibrate_array.sbatch
   sbatch --array=0-69%13 --time=02:30:00 --export=ALL,MANIFEST=crc2-layout-s4-v1 slurm/calibrate_array.sbatch
   ```

3. **Report:** `python -m evaluator.layout_study --analyze --json $AFAR_RESULTS/calibration/layout-study-v1.json`.

**Checks on the records:**
- **Every record is `completed`.**
- **Each record carries its seed's configuration hash:** seed 2 `aade620a521d`, seed 3 `f7c074a53692`, seed 4 `e28db9d7e1ba`.
- **Every record names commit `0e22536`.**

**What it used:**
- **Wall time:** 00:35–02:41 PST, about 2 h.
- **CPU:** 63.9 CPU-hours simulating and 0.8 building, against an estimate of 68.
- **Nodes:** c1–c8 and homacs1–4.

**Two compilers.** The c-nodes have GCC 11.5.0-17 and homacs1–4 still have 11.5.0-14 (`docs/status.md`, issue 20). So the seeds got five prebuilt trees, one per seed and compiler, each 7.6 MB.

| Seed | Records built by 11.5.0-14 | by 11.5.0-17 |
|---|---|---|
| 1 (existing) | 70 | 0 |
| 2 | 0 | 70 |
| 3 | 6 | 64 |
| 4 | 34 | 36 |

These records can't separate compiler from layout. Two things make a compiler effect unlikely:
- **Issue 20's tests found the compilers identical.** They gave identical cycles and LLC misses on 156 candidate–trace pairs, and identical LRU baselines on 28 traces.
- **The pattern doesn't fit a compiler effect.** LRU stays flat while Mockingjay moves on particular traces.

## What the report shows, and how to read it

The report has five sections:
1. **IPC across layouts,** per trace and policy: (max − min) / mean over the four seeds.
2. **Speedup over LRU across layouts,** paired: each seed's policy over the same seed's LRU. This is what ranking candidates depends on.
3. **Each policy's 14-trace geomean speedup under each seed,** its spread, and the policies' order under each seed.
4. **The spread at 10M to 50M simulated:** whether a longer run averages layout out.
5. **Trace 50M–70M:** the warmup history difference (20M against 50M of warmup, seed 1) beside the layout spread on the same instructions, for IPC and for speedup.

**Reading guides, written before any result** (kept as written; not pass/fail rules):
- **The suite.** mj1's gain at the search length was +0.16%. If a policy's 14-trace geomean speedup moves by 0.2% or more across seeds, layout alone can make gains of that size.
- **Per trace.** If a policy's speedup on a trace moves by more than 1% across seeds, single-run comparisons on that trace can't separate candidates by less than that. mj1's g15 led Mockingjay by 3.2% on cactusADM.
- **History against layout.**
  - If the history difference on 50M–70M is about as large as the layout spread, and both are large on the same traces, placement explains the history effect.
  - If history is well above layout on some traces, something else is at work there. That would be the case for the timing-independent placement patch (E3, remedy b).
- **Caveat.** Four layouts give a rough spread: it is the range of four draws. Sizing how many seeds a score needs (E3, remedy a) may take more.

## Results

All spreads are (max − min) / mean over seeds 1–4.

### 1. The ranking holds, but the size of Mockingjay's gain doesn't

| 14-trace speedup over LRU | SRRIP | DRRIP | SHiP | Mockingjay |
|---|---|---|---|---|
| seed 1 | 3.64% | 4.32% | 5.23% | 11.74% |
| seed 2 | 3.75% | 4.29% | 5.22% | 11.11% |
| seed 3 | 3.77% | 4.35% | 5.40% | 11.87% |
| seed 4 | 3.58% | 4.38% | 5.14% | 12.13% |
| spread | 0.18% | 0.09% | 0.25% | 0.91% |

- **The order is the same under every seed:** Mockingjay > SHiP > DRRIP > SRRIP > LRU.
- **Against the suite guide:**
  - **SHiP (0.25%) and Mockingjay (0.91%) pass the 0.2% mark.** Layout alone can make gains the size of mj1's +0.16%, and for Mockingjay several times that.
  - **SRRIP (0.18%) and DRRIP (0.09%) stay under it.**

### 2. Per trace, the built-ins are stable and Mockingjay isn't

| Speedup over LRU, spread | SRRIP | DRRIP | SHiP | Mockingjay | LRU's IPC, spread |
|---|---|---|---|---|---|
| GemsFDTD | 1.57% | 0.10% | 0.24% | 0.97% | 0.04% |
| astar | 0.13% | 0.11% | 0.07% | 0.63% | 0.14% |
| bzip2 | 0.42% | 0.26% | 0.16% | 0.61% | 0.83% |
| cactusADM | 0.35% | 0.24% | 0.49% | **5.70%** | 0.39% |
| gcc | 0.13% | 0.05% | 0.17% | **1.37%** | 0.06% |
| leslie3d | 0.08% | 0.09% | 0.16% | 0.88% | 0.39% |
| libquantum | 1.62% | 0.25% | 0.23% | 0.26% | 0.26% |
| mcf | 0.31% | 0.31% | 0.42% | **1.53%** | 0.18% |
| milc | 0.07% | 0.11% | 0.13% | 0.33% | 0.03% |
| omnetpp | 0.15% | 0.11% | 0.04% | 0.62% | 0.09% |
| soplex | 0.23% | 0.51% | 0.70% | **1.21%** | 0.26% |
| sphinx3 | 1.61% | 1.36% | **2.60%** | **5.84%** | 2.39% |
| xalancbmk | 0.30% | 0.09% | 0.17% | 0.80% | 0.18% |
| zeusmp | 0.21% | 0.16% | 0.19% | 0.13% | 0.11% |

- **LRU's IPC moves less than 0.4% on 12 of 14 traces.** The exceptions are bzip2 (0.83%) and sphinx3 (2.39%).
- **Mockingjay's speedup moves by more than 1% on five traces,** and by almost 6% on cactusADM and sphinx3.
- **Against the per-trace guide:** single-run comparisons of Mockingjay-like candidates can't separate them by less than 1.2–5.8% on those five traces.

**cactusADM, in full** (MPKI = LLC demand misses per 1,000 instructions):

| Seed | LRU IPC | LRU MPKI | Mockingjay IPC | Mockingjay MPKI | Mockingjay speedup | SRRIP speedup |
|---|---|---|---|---|---|---|
| 1 | 1.027 | 9.01 | 1.126 | 6.56 | +9.6% | +11.9% |
| 2 | 1.031 | 9.02 | 1.104 | 6.76 | +7.1% | +12.2% |
| 3 | 1.030 | 9.00 | 1.153 | 6.59 | +11.9% | +12.1% |
| 4 | 1.032 | 9.02 | 1.170 | 6.56 | +13.4% | +12.3% |

- **LRU doesn't move:** same misses and same IPC under every layout.
- **Mockingjay's gain ranges over 6.3 points.** On this trace, SRRIP beats it under seeds 1–3 and loses to it under seed 4.
- **g15's lead didn't hold under other seeds.** mj1's g15 led Mockingjay here by 3.2% under seed 1, which is half of Mockingjay's own range. Run later under seeds 2–4, it was +0.76, −0.99 and −0.11 log points (`docs/score-noise.md`, result 6).

### 3. Where layout acts: through misses, and after the LLC

LLC demand MPKI moves too, but not always as much as IPC:

| Spread over seeds, mean of 14 traces | LRU | SRRIP | DRRIP | SHiP | Mockingjay |
|---|---|---|---|---|---|
| IPC | 0.38% | 0.59% | 0.46% | 0.41% | 1.61% |
| LLC demand MPKI | 0.85% | 0.86% | 0.93% | 0.95% | 3.55% |

- **On sphinx3, misses move for every policy,** by 2.7–15.3%. That fits cache conflicts between colours.
- **On cactusADM, gcc and mcf, Mockingjay's IPC moves more than its misses do:**

  | Trace | IPC spread | MPKI spread |
  |---|---|---|
  | cactusADM | 5.80% | 2.95% |
  | gcc | 1.39% | 0.76% |
  | mcf | 1.50% | 0.41% |

  On cactusADM, seeds 1 and 4 have the same miss rate yet IPC 3.9% apart. There, layout acts partly after the LLC: in DRAM timing (placement picks channel, bank and row), or in which misses the core waits on. Which one wasn't measured.
- **Why Mockingjay is more sensitive than the built-ins wasn't measured.** One difference from the code:
  - **What it trains on:** it learns reuse distances from 32 sampled sets, one per colour. With this LLC, every physical page has exactly one line in a sampled set, and which line it is depends on the page's colour (`seeds/mockingjay.h:64`). So placement changes which accesses train its predictor.
  - **Why that isn't the whole story:** SHiP and DRRIP also learn from fixed set numbers, and they barely moved.

### 4. Longer runs average layout out only slowly

| Simulated | LRU IPC spread | Speedup spread |
|---|---|---|
| 10M | 0.51% | 0.92% |
| 20M | 0.46% | 0.86% |
| 30M | 0.40% | 0.77% |
| 40M | 0.38% | 0.71% |
| 50M | 0.38% | 0.67% |

Both columns are means over traces and policies. If each 10M of run added independent noise, the speedup spread would fall to about 0.41% at 50M. It falls to 0.67%, because a layout's effect persists through the run, as the history differences do (`docs/trace-calibration.md` §5).

### 5. Layout doesn't explain the large history differences

Trace instructions 50M–70M: the history difference is 20M against 50M of warmup under seed 1. The layout spread is across seeds 1–4 on the same instructions, after 20M of warmup.

| Trace | LRU IPC: history / layout | Mockingjay IPC: history / layout | Speedup, mean of 4 policies: history / layout |
|---|---|---|---|
| GemsFDTD | 11.75% / 0.22% | 5.50% / 1.49% | 1.86% / 0.55% |
| astar | 1.52% / 0.30% | 1.55% / 0.79% | 0.06% / 0.39% |
| bzip2 | 0.01% / 0.60% | 0.15% / 1.00% | 0.07% / 0.50% |
| cactusADM | 0.22% / 0.45% | 1.13% / 6.68% | 0.31% / 2.00% |
| gcc | 2.06% / 0.05% | 1.97% / 0.38% | 0.78% / 0.20% |
| leslie3d | 8.01% / 0.51% | 7.88% / 1.33% | 0.11% / 0.35% |
| libquantum | 0.52% / 0.06% | 0.50% / 0.20% | 0.03% / 0.13% |
| mcf | 0.00% / 0.13% | 0.03% / 1.48% | 0.08% / 0.67% |
| milc | 2.85% / 0.14% | 3.46% / 0.70% | 0.23% / 0.29% |
| omnetpp | 1.84% / 0.08% | 1.95% / 0.86% | 0.07% / 0.31% |
| soplex | 2.48% / 0.31% | 2.69% / 1.20% | 0.20% / 0.59% |
| sphinx3 | 3.05% / 3.49% | 3.53% / 7.95% | 0.45% / 3.33% |
| xalancbmk | 1.88% / 0.28% | 1.44% / 1.12% | 0.18% / 0.37% |
| zeusmp | 0.00% / 0.16% | 0.04% / 0.26% | 0.04% / 0.29% |
| **mean over traces and policies** | IPC: history 2.51%, layout 0.73% | | speedup: history 0.32%, layout 0.71% |

**History is far above layout on eight traces** (LRU's IPC):

| Trace | History | Layout |
|---|---|---|
| GemsFDTD | 11.75% | 0.22% |
| leslie3d | 8.01% | 0.51% |
| milc | 2.85% | 0.14% |
| soplex | 2.48% | 0.31% |
| gcc | 2.06% | 0.05% |
| xalancbmk | 1.88% | 0.28% |
| omnetpp | 1.84% | 0.08% |
| astar | 1.52% | 0.30% |

Only sphinx3 fits placement, with history and layout about equal. On cactusADM, layout is the larger of the two.

**Why this rules placement out for the large cases:**
- **A different warmup changes the layout only a little.** It can only change the order in which nearby pages are first touched, so those pages trade physical pages.
- **A new seed changes it completely,** moving almost every page.
- **The complete change barely moved GemsFDTD's LRU IPC** (0.22% over four seeds), so the smaller one can't account for 11.75%.

**So the history effect comes from something else that warmup leaves behind.** ChampSim 410cee6's warmup is a fast mode:
- no register dependencies (`src/ooo_cpu.cc:175`)
- zero cache and pipeline latencies (`src/cache.cc:385`)
- DRAM reads answered at once and writes discarded (`src/dram_controller.cc:111`)

What carries over from that for over 100M instructions is unknown.

**For scoring, history matters less than layout.** History shifts LRU and the policy together, so it mostly cancels in speedup: 0.32% on average, against 0.71% for layout. The exceptions are GemsFDTD (1.86%) and gcc (0.78%).

**The pre-written guide was wrong about the patch.** It said that history well above layout would be the case for the timing-independent placement patch. It isn't: the patch fixes placement, and placement isn't what differs here. The patch's one remaining use is in "What this changes".

## What this changes

- **Layout is a noise floor for Mockingjay-like candidates, larger than mj1's gain:** about 1 point on the suite and up to about 6 points per trace. A single-seed score can't separate such candidates by tenths of a percent. That's what mj1 ranked by.
- **The scoring remedy is averaging over seeds** (E3, remedy a), with LRU's baselines under the same seeds. That's the literature's practice. How many seeds a score needs, and whether only the layout-sensitive traces need them, was the next question. For a candidate's gain over Mockingjay, four seeds leave ±0.09 points (`docs/score-noise.md`, result 6).
- **The patch** (E3, remedy b) **isn't needed for diagnosis.**
  - **Its one remaining use:** under one seed, a candidate's timing can still change which of two nearby pages is first touched, so a candidate and LRU may not share exactly the same layout. How often that happens is unmeasured.
  - **On its own, it isn't a remedy.** A fixed layout keeps its luck, and a search could fit it.
  - **If it's ever needed:** the useful version hashes each page with the seed, which keeps one layout per seed but removes the timing dependence.
- **E1, the rank-agreement run,** needs several seeds for Mockingjay-like candidates. Otherwise it measures layout as much as the score.
- **M2, the access-stream replay,** inherits its recording's layout, both in the LLC sets and in what the L2 lets through. It escapes the DRAM and timing effects of result 3, and every candidate replays the same addresses. Recording each trace once per seed (an LRU-cost run, about 5 CPU-hours per seed at 20M + 50M) would make averaging over seeds nearly free per candidate.
- **The history effect is now an open question of its own:** what warmup's fast mode leaves behind (`docs/future-work-details.md`, E2 and E3).

**Measured since** (`docs/score-noise.md`, result 6): g15 and three other mj1 behaviors under seeds 2–4. g15's cactusADM lead didn't hold. Most layout luck cancels between Mockingjay and its variants, though not enough to judge a 0.16% gain on one seed.

**Not measured here:**
- **Why Mockingjay is more sensitive than the built-ins.**
- **Which of DRAM timing or miss criticality carries the after-LLC effect** (M4 would show it).
