# Layout study: how page placement moves IPC (E3, first step)

**Status:** prepared and checked on 2026-12-11. **Not run.** Submitting it needs approval: 210 one-CPU tasks, about 68 CPU-hours.

## Purpose

This study asks how much a policy's IPC, and its speedup over LRU, change when only the placement of pages in physical memory changes. It answers per trace and per policy, at the search length (20M + 50M), for LRU, SRRIP, DRRIP, SHiP and Mockingjay.

It also puts the layout effect beside warmup's history effect (`docs/trace-calibration.md` §5), to see whether the two are the same size.

## Background

**Pages and placement:**
- **How addresses are mapped.** Programs use virtual addresses, in 4 KB pages. The traces hold only virtual addresses, so ChampSim plays the operating system and gives each virtual page a physical one.
- **How ChampSim picks a physical page.** It hands each new virtual page the next physical page from a list. It shuffles that list once at startup, with the seed `virtual_memory.randomization` (1 in `configs/champsim/baseline.json`; `external/ChampSim/src/vmem.cc`).
- **Why this matters for the LLC.** The LLC is physically indexed. Address bits 6–16 pick its set, and bits 12–16 come from the physical page, so a page's placement picks which 1/32 of the LLC's sets its 64 lines use. Placement also picks each line's DRAM bank and row.
- **Why it matters for a real machine.** An operating system's placement varies from run to run, so a real result is an average over many layouts.

**What we already know** (`docs/trace-calibration.md` §5):
- **History changes results.** The same trace instructions give different results depending on what came earlier in the same run. Trace instructions 50M–70M of GemsFDTD run 11.8% faster under LRU after 20M of warmup than after 50M, and leslie3d 8.0%.
- **The differences persist.** They last for 100M instructions and more. 88–97% of the difference remains when 14 windows of 10M are averaged into one.
- **Placement is the likely cause, untested.** ChampSim places a page when it is first touched, so the order of first touches decides the layout, and warmup's timing changes that order.

**What the literature says:**
- **Layout biases results.** Memory layout biases performance comparisons ([Mytkowicz et al., ASPLOS 2009](https://huang.isis.vanderbilt.edu/cs8395/readings/producing-wrong-data.pdf)). The remedy is to randomize the layout and repeat the runs ([STABILIZER, ASPLOS 2013](https://people.cs.umass.edu/~emery/pubs/stabilizer-asplos13.pdf)).
- **Placement matters for physically indexed caches.** Page placement changes conflict misses in such caches ([Kessler & Hill, TOCS 1992](https://ftp.cs.wisc.edu/markhill/Papers/tocs92_coloring.pdf)).
- **Replacement papers ignore it.** The replacement-policy papers we found each use one layout.

## Design

**One thing varies:** the placement seed. Seeds 2, 3 and 4 are copies of the stock configuration that differ in that one line (`configs/champsim/baseline-placement-seed{2,3,4}.json`). Seed 1 is the stock configuration. Its runs already exist and are reused.

| | Seed 1 (exists) | Seeds 2–4 (new) |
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
- **The study doesn't patch ChampSim.** A patch that places pages independently of timing would be needed to prove that placement causes the history effect. It waits until these results show whether it's needed.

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

## Cost and footprint

- **Tasks:** 210 one-CPU tasks (3 seeds × 5 policies × 14 traces) at 2 GB each.
- **CPU-hours:** about 22.6 per seed, from seed 1's runs, so about 68 in all. The longest task took 62 min, against a `--time` of 2.5 h.
- **Concurrency:** at most 13 tasks per array, so 39 at once for all three. That's about 2–3 h of wall time.
- **Builds:** each seed's first task builds its prebuilt tree, which takes about 1 min and leaves 7.6 MB in `$AFAR_ASSETS/champsim-prebuilt/`.
- **Results:** about 15 MB. No GPU, and no periodic jobs.

## How to run it (once approved)

1. **Commit first,** so the records name a commit that holds the manifests and configurations.
2. **On coe-hpc3 (g17), from `~/AFAR_HPC`, run one canary task first:**

   ```bash
   export TARGETS="builtin:lru builtin:srrip builtin:drrip builtin:ship seeds/mockingjay.h"
   sbatch --array=0 --time=02:30:00 --export=ALL,MANIFEST=crc2-layout-s2-v1 slurm/calibrate_array.sbatch
   ```

   Its record, `calibration/crc2-layout-s2-v1/builtin-lru/GemsFDTD_109B.json`, should be `completed`. Its `env.base_config_sha256` should be that of `baseline-placement-seed2.json`, which starts `aade620a521d`.
3. **Then the rest:** `--array=1-69%13` for seed 2, and `--array=0-69%13` for seeds 3 and 4, with the same command. `python -m evaluator.layout_study --plan` prints them.
4. **Check for failures and resubmit.** `sacct -j <job> --format=JobID,State,ExitCode,Elapsed` shows failed tasks. Resubmitting skips finished pairs.
5. **Report:** `python -m evaluator.layout_study --analyze --json $AFAR_RESULTS/calibration/layout-study-v1.json`.

## What the report shows, and how to read it

The report has five sections:
1. **IPC across layouts,** per trace and policy: (max − min) / mean over the four seeds.
2. **Speedup over LRU across layouts,** paired: each seed's policy over the same seed's LRU. This is what ranking candidates depends on.
3. **Each policy's 14-trace geomean speedup under each seed,** its spread, and the policies' order under each seed.
4. **The spread at 10M to 50M simulated:** whether a longer run averages layout out.
5. **Trace 50M–70M:** the warmup history difference (20M against 50M of warmup, seed 1) beside the layout spread on the same instructions, for IPC and for speedup.

**Reading guides, written before any result.** These are not pass/fail rules.
- **The suite.** mj1's gain at the search length was +0.16%. If a policy's 14-trace geomean speedup moves by 0.2% or more across seeds, layout alone can make gains of that size.
- **Per trace.** If a policy's speedup on a trace moves by more than 1% across seeds, single-run comparisons on that trace can't separate candidates by less than that. mj1's g15 led Mockingjay by 3.2% on cactusADM.
- **History against layout.**
  - If the history difference on 50M–70M is about as large as the layout spread, and both are large on the same traces, placement explains the history effect.
  - If history is well above layout on some traces, something else is at work there. That would be the case for the timing-independent placement patch (E3, remedy b).
- **Caveat.** Four layouts give a rough spread: it is the range of four draws. Sizing how many seeds a score needs (E3, remedy a) may take more.

**What comes next depends on the result.** The E3 remedies, and how E1 is read, are in `docs/future-work-details.md`.
