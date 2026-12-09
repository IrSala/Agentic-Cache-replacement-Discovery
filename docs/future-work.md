# Future work: ideas after the baseline campaign

As of 2026-12-09. These ideas came up after the baseline campaign `crc2-evolve-mj1` (`docs/status.md`). None is built or decided yet. Each is a candidate for the next phase of work, with:
- the evidence from our own runs that motivates it
- what it would take
- what it would cost
- how we'd know it helped

When an idea becomes something a campaign can switch on, it gets a lever document in `docs/levers/`, classed by how it affects results (`docs/levers/README.md`).

| # | Idea | Stage | Class | Cheapest first step |
|---|---|---|---|---|
| 1 | [Evaluate on more instructions](#1-evaluate-on-more-instructions) | evaluation | changes results | Rank agreement between 20M + 50M and 50M + 200M on about 30 of mj1's behaviors: about 530 CPU-hours |
| 2 | [Warm up longer, simulate shorter: 50M + 20M](#2-warm-up-longer-simulate-shorter-50m--20m) | evaluation | changes results | mj1's five finalists, Mockingjay and LRU at 50M + 20M and 50M + 50M: at most about 60 CPU-hours |
| 3 | [Classify misses and their criticality](#3-classify-misses-and-their-criticality) | diagnostics | none at first (a report) | Keep the per-access-type LLC counts ChampSim already writes: no new simulation |
| 4 | [Richer metrics from an LLC access-stream replay](#4-richer-metrics-from-an-llc-access-stream-replay) | diagnostics, then evaluation | none at first | Build the recorder and replay harness, then check them against ChampSim |
| 5 | [LLM categories as a diversity signal](#5-llm-categories-as-a-diversity-signal) | selection, diagnostics | none offline; changes results if used for selection | Label mj1's 899 valid replies offline and test the labels against behavior: GPU only |

**How they connect:**
- Ideas 1 and 2 can share one experiment: the same candidates at several lengths.
- Ideas 3 and 4 share the LLC access stream.
- Ideas 4 and 5 are both ways to tell policies apart beyond per-trace cycles (`docs/campaigns.md` §9).

## 1. Evaluate on more instructions

**Why.** Each candidate is scored on 20M warmup + 50M simulated instructions per trace (`crc2-evolve-v1`). At Mockingjay's level, that window doesn't seem to capture real gains:
- **Calibration flagged it.** At 20M + 50M the built-ins rank as they do at 50M + 200M, but their suite speedups come out 0.7–1.5 percentage points low, outside the ±0.5 pp rule (`docs/trace-calibration.md` §4). That error is about ten times the gains the baseline found.
- **The baseline's gain didn't hold.** mj1's best was +0.160% over its seed at 20M + 50M. At 50M + 200M its top five behaviors scored 0.037–0.049% *below* Mockingjay (job 164531). Against Mockingjay, their cycles changed like this:

  | Trace | 20M + 50M | 50M + 200M |
  |---|---|---|
  | `cactusADM_734B` | −3.11% | −0.76% |
  | `gcc_13B` | −0.34% | +0.31% |
- **Starting from LRU, it worked.** The pilot's gains over LRU were several percent, large enough for the short window's ranking to hold. The problem appears once a campaign is refining a strong seed.

**Options, cheapest first:**
1. **Measure the screening score's rank agreement first.** Pick about 30 of mj1's distinct behaviors spread over the range above the seed, and run them on `crc2-validate-v1` the way job 164531 ran the finalists (`slurm/calibrate_array.sbatch`, `FORCE=1`).
   - **Report:** Spearman and Kendall rank correlation between the two lengths; how often the sign of the gain over the seed agrees; and which traces carry the error.
   - **Cost:** about 18 CPU-hours per Mockingjay-like candidate (job 164531), so about 530 CPU-hours.
   - This is the usual check of a cheap score against the reference, as in neural-architecture search's Kendall τ between a cheap training scheme and the full one (`research_notes/LLC policy and evolutionary search metrics/search_benchmarking_efficiency.md`). It belongs before any large lever comparison.
2. **Evolve at a longer length.** Use `crc2-validate-v1` (50M + 200M) as the search manifest.
   - **Cost per candidate:** about 3.75× (19.2 CPU-hours against 5.1 for LRU).
   - **Wall time:** mcf alone takes about 3.7 h at 50M + 200M, so that becomes a generation's minimum.
   - **Budget:** mj1's 2,673 CPU-hours would buy about 140 evaluations, about 3 generations of 42. mj1 reached 99.7% of its gain by generation 7, so fewer, better-scored generations may still be worth it.
3. **Two-stage (multi-fidelity) scoring.** Score every candidate at 20M + 50M, then rescore a generation's best few at 50M + 200M, and select on the long score where there is one.
   - **Cost:** with 2–4 promotions per generation, about 40–75 CPU-hours per generation on top of mj1's average of about 107.
   - **Build:** an aggregation step that submits the promotion array, and records that say which length each score came from.
   - **Status:** `docs/campaigns.md` §8 lists cascade evaluation as "not planned" because it changes the fitness. That makes it a research lever, compared against mj1 at equal CPU-hours.
4. **Several windows instead of one long one.** Score each trace on more than one region, so a gain that only one phase of a program rewards (as `cactusADM_734B`'s may be) counts for less.
   - **Catch:** ChampSim 410cee6 has no option to start partway into a trace (`src/main.cc` options), so a later window has to be reached by warming through everything before it. Idea 2's cheap warmup is what makes that affordable.

**How we'd know it helped:** at equal CPU-hours, a campaign's finalists show a validated gain over Mockingjay at 50M + 200M, which mj1's didn't.

**Risks:** fewer candidates per CPU-hour, and a run that finds less if its search was really limited by the number of candidates.

## 2. Warm up longer, simulate shorter: 50M + 20M

**Why.** In ChampSim, warmup is much cheaper per instruction than simulation on memory-bound traces. So a longer warmup costs little, and dropping simulated instructions saves the most. A longer warmup might also remove start-up effects; whether `cactusADM_734B`'s short-window gain was one is untested.

**Why warmup is fast.** At 410cee6, the warmup phase skips timing but still trains the caches, branch predictor, prefetchers and replacement state:
- Cache hits and fills take no time (`src/cache.cc:385`, `396`, `619`).
- DRAM answers reads at once (`src/dram_controller.cc:111`).
- Register dependencies are dropped (`src/ooo_cpu.cc:174`).
- A mispredicted branch doesn't stop fetch (`src/ooo_cpu.cc:156`).

**What it would save** (M3's LRU runs; full table in `docs/trace-calibration.md` §4, "Warmup cost"):
- **Per instruction:** warmup costs 3.3–11.3 µs, against 5.6–70 µs during simulation.
- **By trace type:** on memory-bound traces (mcf, libquantum, soplex) warmup is 7–9× cheaper per instruction. On compute-bound ones (bzip2, cactusADM, astar, xalancbmk) it costs about the same.
- **Per candidate, LRU on the 14 traces:**

  | Length | CPU-hours, about | Against today | `mcf_46B` alone |
  |---|---|---|---|
  | 20M + 50M (today) | 5.1 | — | 62 min |
  | 50M + 20M | 3.2 | −38% | about 31 min |
  | 50M + 50M | 5.9 | +15% | about 66 min |

  Since mcf sets a generation's wall time, 50M + 20M would also about halve it.
- **Caveat:** these are estimates. They combine runs from different nodes, which vary by up to 1.6× in speed, and Mockingjay-like candidates run faster than LRU (demo-295a-1: 3.5 CPU-hours per evaluation against LRU's 5.1).

**Does ChampSim keep warmup and simulation tied?** This is what 410cee6's code does:
- **The trace is read once, continuously.** Each trace has one reader, used by both phases in order (`src/main.cc:114-121`, `champsim::main` in `src/champsim.cc`). So the simulated region starts with the instruction right after warmup's last one, with no gap and no re-read.
- **Each phase counts its own instructions.** It counts retired instructions from its own start (`O3_CPU::begin_phase`, `src/ooo_cpu.cc:62-72`) and ends when that count reaches its length. Our records show 50M runs ending at 50,000,000–50,000,004 instructions, overshooting by at most the retire width.
- **The boundary resets statistics only** (`CACHE::begin_phase`, `src/cache.cc:841`). Cache contents, predictors and the replacement policy's state carry over. `initialize_replacement` runs once, before warmup.
- **A trace loops at its end** when `--simulation-instructions` is given. That can't happen at 70M of a 1B-instruction trace.

**What still needs checking:**
- **In-flight instructions.** Up to a ROB's worth (352 entries in `configs/champsim/baseline.json`) are fetched under warmup's zero latencies and retire in the simulated region. That's negligible at 20M, but worth confirming.
- **A compressed clock.** Simulated time runs much faster per instruction in warmup: mcf's 50M warmup instructions take 24.2M cycles, against 1.79B cycles for the 200M that follow. A policy that ages lines by cycles rather than by accesses learns from that compressed clock. The seed is unaffected, since Mockingjay's timestamps count each set's accesses (`current_timestamp` in `seeds/mockingjay.h`), but an evolved candidate might not be.
- **The order the LLC sees during warmup.** Without timing, the LLC sees no latency-driven MSHR merges and different writeback timing. So the state warmup hands over is close to, not the same as, what a timed warmup would leave.
- **A one-trace check before any campaign:** run LRU at 50M + 20M and at 50M + 50M. ChampSim's heartbeat lines print the total instructions retired and the cycle count every 10M instructions. Two things should hold:
  - The two runs' lines should be identical up to 70M instructions, since they share that prefix.
  - The 50M + 20M run's simulated cycles should equal the 50M + 50M run's cycles between its 50M and 70M heartbeats, give or take the few instructions a phase overshoots.

  That confirms the simulated region is the stretch right after warmup, and that it doesn't depend on how long the run goes on.

**What changes downstream:**
- **A new manifest,** `crc2-evolve-v2`, since manifests are immutable. It needs new LRU baselines, and the calibration's ranking rule re-run at the new length. Admission is unchanged, since it was decided at 50M + 200M.
- **Scores aren't comparable with mj1's or the pilot's.** The seed must be scored again, and cross-campaign comparisons go through `crc2-validate-v1`.
- **The duplicate screen's** keys belong to a manifest, so its traces (bzip2 + soplex) need a replay check at the new length.
- **A 20M window is narrower than 50M,** so a single phase could count for more. That pulls against idea 1. Adopt 50M + 20M only if its rank agreement with 50M + 200M is at least as good as 20M + 50M's.

**A cheap first test, which also tells whether the cactusADM gain came from warmup:** run mj1's five finalists, Mockingjay and LRU at 50M + 20M and at 50M + 50M, and compare with the 20M + 50M and 50M + 200M results we already have.
- **What it separates:** 50M + 50M has today's simulated length with a longer warmup. If the cactusADM gain already shrinks there, warmup was the cause; if it survives there but not at 50M + 200M, the window length was.
- **Cost:** at most about 60 CPU-hours.
- **Then:** add the two lengths to idea 1's rank-agreement run (about 30 candidates more at about 9 CPU-hours each).

## 3. Classify misses and their criticality

**Why.** A candidate's fitness is one number, the geomean IPC speedup. The records add only LLC demand MPKI and hit rate per trace. None of this says which misses a policy removed, or whether they were misses that stalled the core. Two policies with the same MPKI can differ in IPC:
- **Misses differ in cost.** One overlapped with other misses costs little; one the core waits on (pointer chasing in mcf) stalls retirement. Qureshi et al., "A Case for MLP-Aware Cache Replacement" (ISCA 2006), builds replacement on that difference.
- **Hit rate can mislead.** CacheForge reports that many of its highest-hit-rate policies gave lower IPC than the baselines (`research_notes/Policy comparison beyond IPC/sources.md`).
- **mj1's gains were narrow:** a handful of traces, and a few percent on one. Per-trace IPC can't say what changed.

**What to measure, cheapest first:**
1. **Misses by access type.** ChampSim's JSON already has LLC hits, misses and merged misses for each access type (`LOAD`, `RFO`, `WRITE`, `TRANSLATION`, `PREFETCH`) and the average miss latency. The records keep only demand MPKI and hit rate. Keeping the rest is a v2 of the metric definitions in `evaluator/results.py`, with no new simulation.
2. **Miss classes.** Compulsory, capacity and conflict misses (the 3C model, Hill and Smith 1989) come from a fully associative LRU cache of the same size. "Replacement misses" are the ones Belady's optimal policy (OPT) would have hit. Together they show which part of the gap between LRU and OPT a policy closes. Both are computed offline from the access stream (idea 4).
3. **Misses by PC.** The load instructions that miss most, per trace, and how a candidate changes them, for diagnosing finalists.
4. **Criticality.** Whether a miss stalled retirement.
   - ChampSim's `RETIRE` event listener (`src/ooo_cpu.cc:708`, loaded with `--listeners`) sees each cycle's retired instructions, which gives stall cycles but not their cause.
   - Blaming a stall on an LLC miss needs the load's miss status at the ROB head, which likely means a small ChampSim patch.
   - That patch would change the binary, so it belongs in a separate diagnostic build, never the scoring build. The evaluator ties scores to a ChampSim commit and compiler (contract §4).

**Use:** diagnostics first, to explain why a finalist wins or loses (`docs/status.md`'s mj1 finalists are the first case). Later, perhaps, as feedback in the prompt ("misses at PC X fell, but they weren't critical") or as a fitness feature. Either would be a lever compared by A/B.

## 4. Richer metrics from an LLC access-stream replay

**The replay (designed, not built).**
- **Record** each trace's LLC request stream once.
- **Replay** a candidate's hooks against it in a small C++ harness, in seconds to minutes per candidate, against about 3.5–5 CPU-hours for a timed evaluation.
- **Why it's sound:** with one core and no prefetchers, the stream from L2 to the LLC depends almost entirely on L1 and L2, not on the LLC's policy, apart from timing effects such as MSHR merges.
- **Sources:** the design is in `research_notes/LLC policy and evolutionary search metrics/llc_oracle_behavioral_metrics.md` (Q3). Parrot's repository shows a recorder made by patching ChampSim.
- **A recorder may not need a patch.** At 410cee6, ChampSim calls the policy's update hook on every LLC lookup, hits and misses alike (misses with `way == NUM_WAY`; `docs/status.md` issue 17). So a logging copy of LRU, built as an ordinary module, would see the stream in lookup order.

**The idea: have the replay report more than whether each access hits.**
- **MPKI and hit rate, by access type,** in the same terms as ChampSim's. Comparing them with ChampSim's own numbers for the built-ins and Mockingjay is also the replay's fidelity check.
- **Reuse distance:** each access's stack distance (global and per set), its histogram per trace, and the policy's hit rate per distance bucket. This shows whether a policy keeps the lines whose reuse lies just beyond the cache's capacity, which is where replacement can win. Mockingjay predicts per-set reuse distances because global ones vary too much (research notes, Q2).
- **The gap to OPT:** Belady's policy on the same stream gives (misses under LRU − misses under the policy) / (misses under LRU − misses under OPT), the share of the possible gain a policy captures, and how often its victims agree with OPT's.
- **Miss classes** from idea 3.
- **Distance between policies:** per-access hit/miss vectors compared by Jaccard similarity or Cohen's kappa. That's a finer behavioral distance than per-trace cycles for `docs/campaigns.md` §9, and it could feed the duplicate screen.

**Checks before trusting it:**
- **Policy independence:** record the stream under LRU and under Mockingjay, and measure how far the two differ.
- **Agreement with ChampSim:** replay MPKI against ChampSim's MPKI, per trace, for the built-ins.

**Limits:**
- The replay gives hits and misses, not IPC, so criticality (idea 3) still needs ChampSim.
- A prefetch configuration (`docs/status.md`, decisions) would make the stream depend on the policy.
- **Size:** at 20M + 50M the 14 traces' LRU demand MPKIs sum to 266.9 (`$AFAR_RESULTS/baselines/crc2-evolve-v1/`), so about 13 million demand misses across the 50M windows, plus hits and writebacks.

## 5. LLM categories as a diversity signal

**The idea.** Ask an LLM to label each candidate with categories from a fixed list, for example:
- **insertion:** most recent, least recent, distant (RRIP), or bypass
- **promotion on a hit**
- **what it predicts from:** PC signature, reuse distance, frequency, or sampled sets and set dueling
- **how it ages lines:** per-set counter, global counter, or cycles
- **its state budget**

Distinct label tuples then count as distinct kinds of policy. That would give a second diversity measure, beside per-trace behavior (`docs/campaigns.md` §9), and could give OpenEvolve's MAP-Elites grid a meaningful axis.

**Why it's attractive:**
- **It runs before simulation, on the GPU only,** which is cheap next to evaluation (`docs/levers/generation/model.md`).
- **It's readable.** "What counts as different?" was the advisor meeting's question (2026-11-14), and a label answers it in words.
- **OpenEvolve's grid ignores behavior today.** Its cells use code length and text difference (`feature_dimensions` defaults to `complexity` and `diversity`; `configs/search/champsim-rewrite-v1.yaml` keeps them). A custom dimension must be a number the evaluator returns, so a category would need an integer code with one bin per category.

**Why it won't get us all the way:**
- **Code says what a program means to do, not what it does.**
  - The pilot's largest behavior held 43 programs, 40 of them textually different, with a median of 81 changed lines. Their extra fields only broke ties that never arose, so every decision was the same (`docs/campaigns.md` §9).
  - A reader of the code would likely label them differently.
- **The distinctions that matter now are finer than any category.** In mj1, three behaviors held 242 of the 536 fully scored candidates, all variants of one Mockingjay lineage. They'd likely share one label, while differing by 0.05% in score.
- **Labels are noisy and depend on the model and the prompt.** They need an agreement check: two samples or two models, compared by Cohen's kappa.
- **Others' experience:** published uses are LLM-judged "same algorithm" clustering (Lee, Chon et al.) and ShinkaEvolve's novelty rejection, which embeds code and asks an LLM when two programs look alike (`research_notes/LLC policy and evolutionary search metrics/search_diversity_process_metrics.md`).

**How to try it:** as one signal in a combination, with code text, embeddings, per-trace results and replayed decisions (idea 4), not as a replacement for behavior.
1. **Offline first.** Label mj1's 899 valid replies, which needs no simulation. Measure how well "same labels" predicts "same behavior" and "different labels" predicts "different behavior", and how often two labelings agree.
2. **If the labels hold up,** use them as a MAP-Elites dimension, or to steer generation (for example, a prompt that asks for a category the island lacks). That's close to the earlier idea of assigning each mutation an idea from a planned list. Either use changes results, so it's an A/B lever against mj1.

## Already recorded elsewhere

Ideas and open items that already have a home:

| Item | Where |
|---|---|
| Per-request LLM seeds, needed before replicate campaigns mean anything (issue 13) | `docs/status.md`, open issues |
| Re-run finalists with `-D_GLIBCXX_ASSERTIONS` before quoting a number (issue 17) | `docs/status.md`, open issues |
| One task per (candidate, trace), overlapping generations, a GPU kept on. mj1 measured 86% efficiency, above the 80% trigger for per-trace tasks, and generation jobs held a GPU for 27% of its active wall time, past the 25% mark for keeping one on | `docs/campaigns.md` §8 |
| Several seeds, one per island; porting and checking Hawkeye first | `docs/levers/selection/starting-programs.md` |
| Thinking mode, and the 27B's behavioral novelty | `docs/levers/generation/model.md` |
| A prefetch configuration (L1D next-line, L2 PC-stride), as CRC-2 and ArchAgent also report | `docs/status.md`, decisions |
| A held-out trace set: score finalists on traces the search never saw, as applied evolutionary-search work does | `research_notes/LLC policy and evolutionary search metrics/search_benchmarking_efficiency.md` |
| A function that computes a policy's state size, instead of checking it by hand | `docs/status.md`, "How a campaign is measured" |
