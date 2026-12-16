# Future work in detail

As of 2026-12-10. This is the long form of `docs/future-work.md`. It has one entry per idea, under the same IDs, and before them the evidence the entries share. None of it is built or decided.

Each entry gives what's known of:
- **why:** the evidence, mostly from our own runs
- **what** it would take, and where it plugs into the code
- **its cost,** and the cheapest **first step**
- **how we'd know it helped,** and the risks

Any idea that changes results becomes a run-spec part and a lever document once it's built (`docs/levers/README.md`). Ideas numbered before this layout are mapped to the new IDs at the end: ideas 1–20 of `docs/future-work.md`, and the §3 techniques, P1–P10 and 12a–g of the draft `docs/pipeline-extensions.md`, which this page replaces.

**Contents:**
- **Background:** 1. What the baseline left open · 2. Where changes plug in · 3. What reaches the model today · 4. What the 14 traces show · 5. Coding-agent practices against our loop
- **Ideas:** E. Evaluation · M. Measurement · F. Feedback · G. Generation · S. Selection · I. Enablers
- **Earlier numbering · Sources**

# Background

## 1. What the baseline left open

**The gain didn't hold.**
- `crc2-evolve-mj1` found +0.160% over its Mockingjay seed at the search length, 20M warmup + 50M simulated instructions.
- At 50M + 200M, its five best behaviors scored 0.037–0.049% *below* Mockingjay (job 164531).

**One trace carried it.**
- Of 193 distinct fully scored behaviors, 24 beat the seed.
- cactusADM carried 160% of their summed log gain (§4).

**No length we can afford is accurate to 0.1%** (`docs/trace-calibration.md` §5).
- **Against the whole trace** (200M + 1B), every option up to the validation length is off by 1.3–4.4% on its worst reference policy, and by 2.7–5.2% per trace.
- **History changes results too.** The same instructions give per-trace results several percent apart depending on what was simulated before them. Page placement isn't the main reason (E3).
- **So does page placement.** Changing only ChampSim's placement seed moves Mockingjay's 14-trace speedup between 11.11% and 12.13%, and its cactusADM speedup between +7.1% and +13.4% (E3, `docs/layout-study.md`).

**Novelty leaks more than validity.** Of 1,050 replies:

| Outcome | Replies |
|---|---|
| Rejected: copies of the parent (62), over the length limit (1) | 63 |
| Failed: compile (65), run time (20), block rules (3) | 88 |
| Valid | 899 (85.6%) |
| Changed the score | 672 |
| Showed a behavior the campaign hadn't seen | 192 |
| Beat the best so far | 4 |

**Two constraints shape every design:**
- **No internet on the compute nodes,** g17 included (`docs/sjsu-hpc-workflow.md`). Outside context has to be staged from coe-hpc1.
- **A local 27B model with a tight context.** We run Qwen3.6-27B FP8 with thinking off, a 65,536-token context and `max_tokens` 14,336 (`qwen3.6-27b-fp8-v2`).
  - The median prompt is already about 18,000 tokens.
  - A 40 GB A100 fits only 2–3 Mockingjay-length requests at once.
  - A generation of 42 took 30–53 min on an A100, against 8–14 min on an H100.

**The costs are lopsided.**
- **An evaluation costs about 3.9 CPU-hours.**
- **A reply costs seconds of GPU time.**
- So spending model calls in order to simulate less pays (`docs/levers/generation/model.md`).

## 2. Where changes plug in

**The pipeline is more modular than OpenEvolve's own CLI would be.**
- **Campaigns don't run `openevolve-run`.** Our generation stage (`generate` in `controller/campaign.py`) owns the loop from parent to candidate: sample a parent, build the prompt, call the LLM, parse the reply, write the candidate.
- **It uses OpenEvolve only as a library,** through one module (`controller/oe_adapter.py`).
- **So generation techniques fit in that function** plus a prompt template, without forking OpenEvolve.

| Seam | Code | What it does today | What it could carry | Ideas |
|---|---|---|---|---|
| **Generation** | | | | |
| Prompt profile | `configs/prompts/<name>/`: `system_message.txt`, OpenEvolve template overrides, `fragments.json`. Immutable; `run.json` records its sha256 | Text only | A research digest, trace descriptions, directives, banned mechanisms | F2, G5, G8 |
| Template variables | OpenEvolve 0.4.0's `PromptSampler.build_prompt(**kwargs)` fills extra placeholders in the user template. `oe_adapter.build_prompt` passes none yet | Nothing | Text chosen per request: an assigned idea, a paper card, lessons, a second parent, the evaluation report | F1, G6–G9 |
| The LLM call | `oe_adapter._ask` and `generate`: one user message and one reply per request, all sent at once. `generate` accepts a stand-in `client`, which the self-test uses | Single turn | Several turns: plan then code, repair, review, best-of-n, tool calls | G1, G3, G5, G12, G14 |
| The candidate gate | `campaign.generate`, after `parse_rewrite` | Rejects replies with no code, copies of the parent, and code over `max_code_length` | Static checks, the syntax check, a build, a smoke run and unit tests before evaluation, with repair turns | G1–G3 |
| Prompts per island | `campaign.generate` assigns request i to island i mod 3 | One system message for all | A message or directive per island. OpenEvolve 0.4.1 adds this natively (#496) | G6, I2 |
| Feedback | Evaluator artifacts → `summary_to_result` → `include_artifacts` in the child's prompt | Status and compiler output, shown only to a program's children | Per-trace changes, miss classes, wrong evictions | F1, F3 |
| Generation records | `generations/<g>/generation.json`: each entry's prompt, reply, token use and seconds | One prompt and one reply | Every turn, the generation's plan, the cards each request got. Readers ignore fields they don't know, so new ones are safe | I1 |
| Offline bench | `controller/llm_replay.py`: replays recorded prompts, checks replies up to compiling, compares arms with McNemar's test | Arms differ only by model | Arms that differ by strategy | I1 |
| **Evaluation** | | | | |
| Manifest | `configs/experiments/<id>.json`: traces, warmup and simulation lengths, baseline, fitness. Immutable | One length for all traces | Other lengths, a length per trace, more traces | E1, E4, E6, E10 |
| Evaluation policy | `evaluator/policies/<name>.py`: `preflight`, `static_check`, `build`, `run`, `score`. The duplicate screen already stops a run partway | One contiguous window per trace | Staged traces, early stopping | E8 |
| Records | `evaluator/results.py`, schema version 1, five metrics; the raw ChampSim JSON is kept per trace | IPC, instructions, cycles, LLC demand MPKI, LLC hit rate | More metrics, computed from the raw output for old evaluations too | M1 |
| Fitness | `evaluator/fitness.py`: `geomean_ipc_speedup`, version 1, named by the manifest | A geomean over traces | A robust aggregate, a cost term | E9, E11 |
| Into OpenEvolve | `summary_to_result` in `evaluator/openevolve_adapter.py`: `combined_score`, `speedup_<trace>`, the summary's metrics, artifacts | Everything, timings included | Fewer metrics; a number that becomes a MAP-Elites dimension (`database.feature_dimensions`) | F1, S1, S2 |
| Campaign stages | `campaign.aggregate` and `submit_evaluation` | One evaluation array per generation | Promotions to a longer window; one task per trace | E5 |
| Simulator build | One scoring build per ChampSim commit and compiler (contract §4) | The stock configuration | A separate diagnostic build (stream recorder, criticality counters, another placement seed); a patched scoring build | E3, E7, M2, M4 |

**Cautions about these seams:**
- **A placeholder must always be filled.** The template is filled with Python's `str.format`, which ignores extra keys but raises on a missing one. So a profile whose template uses `{assigned_idea}` only works with a strategy that fills it. The resolver should check the pair, as it already checks a profile's `requires`.
- **The adapter is pinned to 0.4.0.** `check_version` refuses anything else, because the adapter mirrors 0.4.0's worker. Since we own the loop, staying on 0.4.0 is fine (I2).
- **The replay can't see behavior.** It measures replies only up to compiling. Measuring Novel? needs the bzip2 + soplex screen on the distinct replies that compile (the prompting doc, Part III.2, level 3), about half a CPU-hour per reply: bzip2 runs about 7 minutes and soplex about 22.
- **An evaluation change is a new manifest or version.** A new manifest needs new LRU baselines and the seed rescored, and its scores don't compare with mj1's. Cross-campaign comparisons go through `crc2-validate-v1`.

## 3. What reaches the model today

From OpenEvolve 0.4.0's `PromptSampler` and the example prompt in `reports/Example built prompt (mj1 generation 15).md`:

| Part of the prompt | What it shows | Problem |
|---|---|---|
| Current Program Information | `Fitness: 1.1192`, a focus line, "No feature coordinates", "Consider simplifying" | **Only the fitness.** The parent's per-trace results, the very thing a mutation should act on, never appear. The focus line compares the parent with the island's Nth-best program, not with its own parent |
| Previous Attempts | For each of the island's top programs: every metric in `summary_to_result` (`build_seconds`, `combined_score`, `run_seconds` and the 14 `speedup_<trace>` over LRU), alphabetically, then an outcome | **The outcome label is meaningless.** "All improved" only if every numeric metric rose against the program's own parent; "all regressed" only if every one fell; otherwise "Mixed results". With 17 metrics, timings among them, that's 1,974 of 2,058 history entries in mj1 |
| Top Performing Programs | Code, then "Key features: Performs well on X" for every metric | **Constant text:** the same phrase for all 17 metrics, including `build_seconds` |
| Parent's artifacts (`include_artifacts`) | Status, reason, compiler output | **Only build problems.** Nothing about the results |

**Three things are missing:**
- what changed against the parent, trace by trace
- what each trace is like and what it rewards
- which metric moved besides IPC

**The evidence on how much detail helps is mixed:**
- **"Let the Barbarians In":** moderate feedback (the 5 worst scenarios) beat both minimal and full per-trace detail on one systems task: 13.0% cost reduction, against 7.7% and 10.2%.
- **MoMHa:** full per-example traces beat compressed feedback by 16 points, on text classification.
- **JET:** diagnostics helped a little, 0.698 against 0.658.
- **Agentic Architect** kept scores separate from diagnostic feedback.
- **MELC's "explain" step** returns per-trace IPC against Mockingjay, MPKI, and mistakes against Belady on 256 sampled sets.

So the amount of detail is itself a lever to compare, not a choice to settle by argument.

## 4. What the 14 traces show

**The evaluator measures more than it reports.**
- **On disk:** every evaluated trace keeps ChampSim's full JSON output (`raw/<trace>.champsim.json` beside each record). For every cache level, it holds the hits, misses and merged misses for each access type (`LOAD`, `RFO`, `WRITE`, `TRANSLATION`) and the average miss latency. It also has the DRAM's row-buffer hits and bus congestion, and the core's cycles, instructions and branch mispredicts.
- **As metrics:** records keep only five (`evaluator/results.py`).
- **To OpenEvolve:** the geomean, the 14 speedups over LRU, and the build and run seconds.

**The table.**
- **Sources:**
  - the LRU baselines' raw ChampSim output
  - the Mockingjay seed's evaluation (`89b4e98155c5361e`)
  - mj1's 193 distinct behaviors among its fully simulated candidates
- **Columns:**
  - **"MPKI → IPC":** the rank correlation, across those behaviors, between a candidate's change in LLC demand MPKI and its change in IPC, both against the seed.
  - **"Share of variance":** each trace's share of the variance of log fitness across behaviors.
- **Reproduce:** the scripts ran on coe-hpc1 on 2026-12-10 from the session's scratch space. They aren't in the repo yet (I3).

| Trace | LRU demand MPKI | LRU hit rate | Mockingjay vs LRU | Mockingjay hit rate | MPKI → IPC | Share of variance | What it tests |
|---|---|---|---|---|---|---|---|
| `mcf_46B` | 71.0 | 16.4% | +32.1% | 36.8% | 0.99 | 16% | Reuse hidden in a very large, irregular working set. The heaviest memory load and the longest run (2,820 s under LRU) |
| `sphinx3_2520B` | 7.9 | 34.1% | +93.9% | 83.8% | 0.98 | 27% | A working set LRU thrashes but a reuse predictor keeps: MPKI falls 75%. The largest gain, and where a mistake costs most |
| `GemsFDTD_109B` | 24.1 | 13.0% | +15.6% | 24.8% | 0.98 | 13% | Mixed reuse under heavy traffic |
| `soplex_66B` | 27.2 | 22.5% | +13.1% | 38.2% | 0.99 | 11% | Mixed reuse under heavy traffic; one of the two duplicate-screen traces |
| `omnetpp_340B` | 17.0 | 20.3% | +3.7% | 23.2% | 0.98 | 10% | Mixed reuse, modest gains |
| `libquantum_1210B` | 30.2 | 0.0% | +9.8% | 6.0% | 0.89 | 2% | LRU gets no hits: the working set cycles beyond the cache. Gains come from insertion or bypass that keeps a fraction of it. Almost no RFOs |
| `leslie3d_1116B` | 30.6 | 1.5% | +4.3% | 10.4% | 0.92 | 2% | Same pattern as libquantum, with heavy RFO and writeback traffic |
| `cactusADM_734B` | 9.0 | 0.3% | +9.6% | 27.4% | 0.82 | 5% | Same pattern; it carried all of mj1's net gain, and its gain shrinks at 50M + 200M |
| `milc_360B` | 25.3 | 0.0% | +1.5% | 0.6% | 0.30 | 0.4% | Same pattern; IPC barely follows MPKI |
| `zeusmp_600B` | 3.2 | 0.3% | 0.0% | 0.5% | 0.96 | about 0 | Same pattern, at low traffic; no policy has moved it |
| `gcc_13B` | 17.1 | 3.7% | +2.8% | 9.0% | 0.53 | about 0 | IPC follows MPKI only weakly; its gain also flips with the window length |
| `xalancbmk_748B` | 2.1 | 31.4% | +3.3% | 36.0% | 0.97 | 6% | Low traffic, recency-friendly |
| `bzip2_183B` | 1.3 | 77.5% | +1.2% | 79.0% | 0.98 | 8% | Nearly fits in the LLC; the other duplicate-screen trace |
| `astar_163B` | 0.9 | 46.3% | −0.3% | 34.3% | 0.91 | 2% | **Recency-friendly: Mockingjay loses here** (MPKI +22%). A guard against over-aggressive prediction |

**What it shows:**
- **Five traces decide most of the ranking.** sphinx3, mcf, GemsFDTD, soplex and omnetpp hold 76% of the variance in fitness among behaviors.
- **Most of that variance is losses.** Take the 215 mj1 evaluations that ran all 14 traces and weren't duplicate-screen matches. 148 of them (69%) ended more than 0.5% below the seed, and 83 (39%) more than 5% below.
- **The gains came from somewhere else.** Among the 24 behaviors above the seed:
  - **cactusADM carries more than all of the net gain:** 160% of the summed log gain, with the other traces subtracting.
  - **21 of the 24 fall below the seed without it.**
  - **The best candidate (`c1e19ac19bf9b4fa`, 1.119225)** gained on 5 traces and lost on 8. Over the 13 traces other than cactusADM, it was 0.07% below the seed:

  | Trace | IPC vs the seed | LLC demand MPKI vs the seed |
  |---|---|---|
  | cactusADM | +3.22% | −2.0% |
  | soplex | +0.58% | −0.5% |
  | astar | +0.48% | −17% |
  | GemsFDTD | −1.19% | +1.1% |
  | xalancbmk | −0.33% | +1.0% |
- **Demand MPKI is a good proxy for IPC on 11 traces and a poor one on 3.**
  - **The three are gcc (0.53), milc (0.30) and cactusADM (0.82).** cactusADM's +3.2% came from 2% fewer misses.
  - **Possible causes:** which misses a policy removes (critical or overlapped), and the writebacks that demand MPKI ignores.
  - **Writebacks are a fifth to a third of LLC accesses** on the six heaviest traces under LRU: mcf 18%, leslie3d 23%, libquantum 24%, milc 24%, soplex 29%, GemsFDTD 32%.
- **Average LLC miss latency varies by trace,** from 168 cycles (astar) to 314 (bzip2) under LRU, and policies change it (mcf: 226 under LRU, 194 under Mockingjay). It's already in the raw output: a cheap first signal of contention and miss overlap.
- **cactusADM is also sensitive to what ran before.** On the same instructions, LRU's IPC there differs by 10–11% between the short runs and the 200M + 1B run's second pass (`docs/trace-calibration.md` §5).

## 5. Coding-agent practices against our loop

**Today's coding agents do four things our loop doesn't:**
- **They reason before acting.** We run thinking off.
- **They call tools to check their work and to look things up.** We put everything into one 18,000-token prompt.
- **They test and iterate.** We take one shot per candidate.
- **They keep working notes.** We have only OpenEvolve's database.

**Our costs favor the agent pattern.** GPU time is cheap here and CPU simulation is dear, so "generate and check a lot on the GPU node, simulate little" fits.

| Practice | What agents do | Our version |
|---|---|---|
| Reason before code | Thinking mode, plan mode | G5 |
| Check with tools | Compile, run tests, lint | G1, G2 |
| Look things up only when needed | grep and read on demand, instead of a full context | G14 |
| Generate many, verify cheaply, spend on few | Best-of-n with tests. AlphaCode filters thousands of samples by tests and clusters them by behavior | G12 |
| State a hypothesis, then check it | Predict test outcomes before running | F4 |
| Review before running | A reviewer agent or a critic pass | G3, G4 |
| Edit with diffs | Search/replace edits, not rewrites | G13 |
| Keep working notes | Progress files, todo lists, memory | G7 |
| Roles | Planner, implementer, reviewer, analyst. With one local model, roles are prompts on the same server | G6, G3 |
| Use the right tool | Call a solver instead of guessing numbers | G11 |

# E. Evaluation: what the score measures and what it costs

### E1. Measure the search score's rank agreement

**Why.** Each candidate is scored on 20M warmup + 50M simulated instructions per trace (`crc2-evolve-v1`). At Mockingjay's level, that window doesn't seem to capture real gains:
- **Calibration flagged it.** At 20M + 50M the built-ins rank as they do at 50M + 200M, but their suite speedups come out 0.7–1.5 percentage points low, outside the ±0.5 pp rule (`docs/trace-calibration.md` §4). That error is about ten times the gains the baseline found.
- **The baseline's gain didn't hold.** Against Mockingjay, g15's cycles changed by −3.11% on cactusADM and −0.34% on gcc at 20M + 50M, and by −0.76% and +0.31% at 50M + 200M (job 164531).
- **Starting from LRU, it worked.** The pilot's gains over LRU were several percent, large enough for the short window's ranking to hold. The problem appears once a campaign is refining a strong seed.
- **Others search short too, unchecked.** ArchAgent v2 evolves at 15M + 60M and validates at 50M + 200M. MELC evolves at 20M + 50M and validates at 50M + 100M on 33 traces, 16 of them held out. Neither reports its rank agreement.

**What.**
- **Pick the candidates:** about 30 of mj1's distinct behaviors, spread over the range above the seed.
- **Run them:** on `crc2-validate-v1`, the way job 164531 ran the finalists (`slurm/calibrate_array.sbatch`, `FORCE=1`).
- **Report:**
  - Spearman and Kendall rank correlation between the two lengths
  - how often the sign of the gain over the seed agrees
  - which traces carry the error
  - every 50M + N length and 10M segment, which the heartbeats give at no extra cost (`docs/trace-calibration.md` §5, fact 1)
  - agreement on each candidate's gain over the seed, not only on its speedup over LRU. Most of the window's error cancels in that difference: the finalists' per-trace gains moved by 0.4 points between the lengths, where Mockingjay's speedup moved by 2.7 (`docs/score-noise.md`)
- **Precedent:** this is the usual check of a cheap score against the reference, as in neural-architecture search's Kendall τ between a cheap training scheme and the full one (`research_notes/LLC policy and evolutionary search metrics/search_benchmarking_efficiency.md`).

**Cost:** about 18 CPU-hours per Mockingjay-like candidate (job 164531), so about 530 CPU-hours per placement seed.

**Before it: the layout study (E3), now done.** It found that placement moves Mockingjay's per-trace speedup by up to about 6%, and its suite speedup by about 1 point. So Mockingjay-like candidates need several placement seeds at both lengths, with LRU under the same seeds; otherwise the agreement measures placement as much as the score. At the search length, one seed leaves ±0.18 on a candidate's gain over Mockingjay and four leave ±0.09 (`docs/score-noise.md`, result 6). The noise at 50M + 200M isn't measured.

**What seven candidates already show** (`docs/score-noise.md`, result 7). mj1's five finalists, `3705d43b` and `041c5a4f` have run at 50M + 200M, all under seed 1.
- **All seven gain over Mockingjay in the first 50M simulated instructions and lose in every 50M after that.**
- **So the question to lead with** is which window predicts the whole run's gain. Each candidate's heartbeats give every 50M + N prefix and every later window, at no extra cost.
- **They're three distinct behaviors,** all near or above the seed at the search length, which is too few and too alike to choose a window. About 10 more distinct behaviors, some below the seed, would cost about 160 CPU-hours (15–17 each) and come before the full 30.
- **If a later window predicts best,** check it with real short runs. ChampSim's fast warmup doesn't leave the same state as detailed simulation (E2), so 100M + 50M isn't the same as simulated instructions 50M–100M of a 50M + 200M run.

**What it decides:** whether E4 or E5 is needed, and which traces E6 would lengthen. It belongs before any large lever comparison.

### E2. Change the warmup and window split

**Status: answered on 2026-12-10, from existing logs** (`docs/trace-calibration.md` §5). Neither option asked about is a cheap route to accuracy.

**50M + 20M** (warm up longer, simulate shorter):
- **It's faster:** about 38% less CPU per candidate (§4 there), and it halves mcf's wall time.
- **It gives the same wrong answer:** mj1's finalists beat Mockingjay by about 0.15%, as they did at 20M + 50M. Their edge disappears only past 150M simulated instructions.

**A much longer warmup:**
- **It's cheaper per instruction:** about a third of simulation's cost over the 14 traces. The saving ranges from 9× on libquantum to 1.2× on xalancbmk.
- **It doesn't buy accuracy by itself.** At about equal cost, more simulation matched or beat more warmup against the whole trace. After 200M of warmup, SRRIP came out 2.1–3.2% high at windows up to 100M.
- **Its one consistent effect is on Mockingjay.** Short warmups understate its speedup by 2.5–3.5% against the whole trace, more than they understate the built-ins. Among Mockingjay variants that learn alike, that mostly cancels.

**What the study found instead.** The same instructions give per-trace results several percent apart after different histories, and the differences outlast what a cache holds.
- **Not warmth, and not placement.** The layout study (E3) ruled out page placement for the large cases: four placement seeds move GemsFDTD's LRU IPC by 0.22%, while history moves it by 11.75%.
- **So something else that warmup's fast mode leaves behind carries over.** What it is, is open. The items below are candidates.

**Still open:**
- **In-flight instructions.** Up to a ROB's worth (352 entries) is fetched under warmup's zero latencies and retires in the simulated region. That's negligible at 20M, but unconfirmed.
- **A compressed clock.**
  - Simulated time runs much faster in warmup: mcf's 50M warmup instructions take 24.2M cycles, against 1.79B cycles for the 200M that follow.
  - A policy that ages lines by cycles rather than by accesses learns from that compressed clock.
  - The seed is unaffected, since Mockingjay's timestamps count each set's accesses (`current_timestamp` in `seeds/mockingjay.h`). An evolved candidate might not be (G3 could check for it).
- **What the LLC sees during warmup.** Without timing, there are no latency-driven MSHR merges, and writebacks are timed differently. So the state warmup hands over is close to, not the same as, what a timed warmup would leave.

**What any change of length needs:**
- **A new manifest.** Manifests are immutable.
- **New LRU baselines,** and the calibration's ranking rule re-run at the new length.
- **The seed rescored.** Scores don't compare with mj1's or the pilot's; cross-campaign comparisons go through `crc2-validate-v1`.
- **A replay check of the duplicate screen.** Its keys belong to a manifest, so its traces (bzip2 + soplex) need checking at the new length.

### E3. Measure and remove page-placement noise

**Status: measured on 2026-12-11** (`docs/layout-study.md`). Placement is real noise, and large for Mockingjay-like policies, but it isn't what makes results depend on history. Most of it cancels between a candidate and Mockingjay under the same seed, but not enough for one seed (`docs/score-noise.md`, result 6). Removing it is open.

**Why it was raised** (`docs/trace-calibration.md` §5). The same trace instructions differ when simulated after a short warmup and after about 1B instructions of history:
- **in IPC:** by 3.8–7.6% on average, and by up to 36%
- **in per-trace speedup over LRU:** by 1.4–2.4% on average, and by up to 26%

ChampSim places pages by timing, so placement was the suspect. It hands each new virtual page the next physical page from a list, shuffled once with a fixed seed (`randomization: 1`; `src/vmem.cc`). The LLC and L2 are physically indexed, so placement decides which sets a page's lines use, and also their DRAM channel, bank and row.

**What the layout study found** (LRU, SRRIP, DRRIP, SHiP and Mockingjay at 20M + 50M under placement seeds 1–4; 64 CPU-hours):
- **Rankings hold.** The order is Mockingjay > SHiP > DRRIP > SRRIP under every seed.
- **Mockingjay's gain doesn't.** Its 14-trace speedup ranges from 11.11% to 12.13%, about six times mj1's +0.16%. The built-ins' move by 0.09–0.25%.
- **Per trace, Mockingjay's speedup moves by more than 1% on five traces:**
  - cactusADM by 5.7% (from +7.1% to +13.4%)
  - sphinx3 by 5.8%
  - mcf, gcc and soplex by 1.2–1.5%

  mj1's g15 led Mockingjay on cactusADM by 3.2%, under one seed.
- **Part of the effect is after the LLC.** On cactusADM, gcc and mcf, Mockingjay's IPC moves more than its LLC misses do.
- **Longer runs help slowly.** The mean speedup spread is 0.92% at 10M simulated and 0.67% at 50M.
- **Placement is not the history effect.** Four seeds move GemsFDTD's LRU IPC by 0.22% and leslie3d's by 0.51%; history moves them by 11.75% and 8.01%. Only sphinx3 fits placement. What carries over from warmup is open (E2).

**The remedies, in the light of that:**

| Remedy | What it does | Cost and catch | Where it stands |
|---|---|---|---|
| (a) Average over placements | Score each candidate under k placement seeds, with LRU's baselines under the same k | k× the CPU. At 20M + 50M, k = 4 leaves ±0.09 on a gain over Mockingjay, at about 15 CPU-hours per candidate | The literature's practice, and the main candidate. Cheapest as a second stage, only for candidates near or above the best |
| (b) Place pages independently of timing | A small patch to `va_to_pa`: the physical page becomes a hash of the virtual page | A patched scoring build and new baselines. Results no longer match stock ChampSim or published numbers | Not needed for diagnosis. On its own it keeps one layout's luck, which a search could fit. Its one use is the candidate-specific reordering below. A hash that includes the seed would combine it with (a) |
| (c) Place pages during warmup | A warmup long enough that most pages are first touched before the scored region | Removes only the part that differs by candidate | Doesn't touch layout luck, which is the large part |

**Still open:**
- **How many seeds a score needs: sized** (`docs/score-noise.md`, result 6).
  - **Between the built-ins, luck doesn't cancel.** Under the same seed, two built-ins differ by as much as each differs from LRU.
  - **Between Mockingjay and its variants, most of it does.** A candidate's suite gain over Mockingjay moves by 0.09 points per seed (SD), against 0.39 for Mockingjay's speedup over LRU.
  - **So one seed leaves ±0.18 on a gain, and four leave ±0.09.**
  - **Still to build:** the second stage that rescores contenders under three more seeds. It changes which candidates are kept, so it's an A/B lever, like E5.
- **mj1's g15 doesn't keep its cactusADM lead:** +3.16 under seed 1, and between −0.99 and +0.76 under seeds 2–4. Its suite gain averages −0.02 over those seeds.
- **Placement that differs by candidate.** Under one seed, a candidate's timing can reorder nearby first touches during the simulated phase. So a candidate and LRU may not share exactly the same layout. This is unmeasured; measuring it needs a diagnostic build that prints the page map.
- **Why Mockingjay is more sensitive than the built-ins.** One part of its design depends on placement: with this LLC, each physical page has exactly one line in its 32 sampled sets, and which line that is depends on placement. But SHiP and DRRIP also learn from fixed sets.

**Class:** the study changed nothing. Each remedy changes results.

### E4. Search at a longer length

**What:** use `crc2-validate-v1` (50M + 200M) as the search manifest.

**Cost:**
- **Per candidate:** about 3.75×, 19.2 CPU-hours against 5.1 for LRU.
- **Wall time:** mcf alone takes about 3.7 h at 50M + 200M, so that becomes a generation's minimum.
- **Budget:** mj1's 2,673 CPU-hours would buy about 140 evaluations, about 3 generations of 42. mj1 reached 99.7% of its gain by generation 7, so fewer, better-scored generations may still be worth it.

**Caveat:** 50M + 200M is itself 2.0% high on SRRIP and 0.46% low on Mockingjay against the whole trace (`docs/trace-calibration.md` §5). It's the validation length, not the truth.

**Needs:** E1 first.

### E5. Score in two stages

**What:** score every candidate at 20M + 50M, then rescore a generation's best few at 50M + 200M, and select on the long score where there is one (multi-fidelity scoring).

**Cost:** with 2–4 promotions per generation, about 40–75 CPU-hours per generation on top of mj1's average of about 107.

**Build:** an aggregation step that submits the promotion array, and records that say which length each score came from.

**Status:** `docs/campaigns.md` §8 lists cascade evaluation as "not planned" because it changes the fitness. That makes it a research lever, compared against mj1 at equal CPU-hours.

**How we'd know any of E4–E6 helped:** at equal CPU-hours, a campaign's finalists show a validated gain over Mockingjay at 50M + 200M, which mj1's didn't. The risk is fewer candidates per CPU-hour, in a run whose search was really limited by the number of candidates.

### E6. Give unstable traces longer windows

**What:** lengthen only the traces whose ranking is unstable across windows, as cactusADM and gcc appear to be.

**Cost:**
- cactusADM and gcc take 999 and 1,320 s under LRU at 20M + 50M.
- Running them at 50M + 200M costs about 3.75× on those two traces only.
- mcf would still set a generation's wall time.

**Needs:**
- E1's per-trace agreement, to choose the traces
- a manifest format with a length per trace

**Risk:** another tuned choice that can overfit the calibration set. A held-out trace set would guard against it (E10).

### E7. Score several windows per trace

**Why.** Spreading the window helps more than lengthening it (`docs/trace-calibration.md` §5). Inside the 200M + 1B runs:
- **Five 10M windows** spread over the trace have a per-trace error of 1.65%, against 3.32% for one 50M window after the same warmup.
- **Ten 10M windows** have 0.95%, against 2.58% for one 100M window.
- **Spreading also discounts phase-bound gains.** A gain that only one phase of a program rewards, as cactusADM's appears to be, counts for less.

**The catch: reaching the windows.**
- **No skipping ahead:** ChampSim 410cee6 has no option to start partway into a trace, and runs one warmup and one simulated phase (`src/main.cc:114-121` builds that phase list).
- **Warming through costs:** windows spread over the trace have to be reached by warming through it, and warmup is only about 3× cheaper than simulation here.
- **Spread windows cost 28.5–33.6 CPU-hours per candidate,** 1.7–2× the validation length.

**What it would take:**
- **A patched scoring binary,** with a phase list that alternates warmup and simulation (contract §4).
- **New baselines** and a calibration of its own.
- **Something cheaper to warm with,** to make it affordable:
  - **functional warming,** which feeds only the caches (SMARTS)
  - **checkpoints** of a warmed state

**SimPoint isn't an alternative here:** each CRC-2 trace is already one 1B-instruction SimPoint region.

**Fit:** research-grade.

### E8. Stop clear losers early

**Why:**
- 69% of mj1's full evaluations ended more than 0.5% below the seed, and 39% more than 5% below. Each cost about 3.9 CPU-hours.
- Five traces explain 76% of the variance (§4), so a few of them predict a loser early.

**How:**
- **Race the candidates.** Run a first group of traces, then stop a candidate that's far enough below the seed on that group (racing, as in F-Race and irace, or successive halving).
- **The machinery exists.** The duplicate screen already stops a candidate's runs partway.
- **The trace order has to balance** prediction against the longest-first rule. mcf is both the heaviest and the slowest (2,820 s), but sphinx3, GemsFDTD, soplex and omnetpp run 670–1,430 s.

**Records:** a stopped candidate's record says it was stopped, and on which traces. Its fitness is estimated from those traces or set below the seed, never copied as if measured (`docs/levers/README.md`).

**First test, offline** (as for the duplicate screen): replay mj1's records under several first groups and thresholds. Report:
- the CPU-hours saved
- how many later-improving candidates would have been stopped

**Class:** changes results, since a stopped loser's score is estimated, not measured.

### E9. Use a fitness robust to one-trace gains

**Status: re-ranked offline on 2026-12-11** (`evaluator.robust_rank`, `docs/score-noise.md` result 4).
- **Two versions agree with the validation run:** dropping each behavior's best trace, or counting losses twice.
  - Both put all five finalists below the seed, where they landed at 50M + 200M.
  - Both leave at most one behavior above the seed, by +0.004 and +0.017 log points.
- **The behaviors they prefer** gain a little on 5–7 traces.
- **Two versions don't work as built.** Weighting traces by placement precision, and the median, favor behaviors that lose on average.
- **Under other placement seeds** (`docs/score-noise.md`, result 6), the top behaviors under "drop best" and "traces up" kept gains over Mockingjay, the top one under "losses x2" didn't, and today's top one, g15, lost its gain.
- **At 50M + 200M** (result 7), neither of the two gains held. "Drop best" under seed 1 had put both candidates at about zero (+0.004 and −0.023), so it would have claimed no gain.
- **What's left:** judging the versions on E1's agreement data, and the A/B campaign.

**Why:** a geomean over 14 traces lets one trace's effect decide selection. mj1's whole gain sat on cactusADM (§4).

**What:** a new fitness version. Two examples:
- the geomean minus a penalty for each trace that loses more than x%
- the geomean over traces after dropping the single best

Milder guards are F1's concentration line (prompt only) and S1's traces-improved dimension (selection).

**First step, offline:**
- Re-rank mj1's 193 behaviors under each version, and under S1.
- See whether the validated finalists change. Job 164531 already has five at 50M + 200M.
- If the robust ranking agrees better with 50M + 200M, it's worth a campaign.

**Class:** changes results, an A/B lever.

### E10. Check generality

Score finalists, not campaigns, under conditions the search never saw:
- **A held-out trace set,** as applied evolutionary-search work does: CRC-2's other traces, and later SPEC CPU2017 or graph workloads (`research_notes/LLC policy and evolutionary search metrics/search_benchmarking_efficiency.md`).
- **Prefetchers on:** L1D next-line and L2 PC-stride, as CRC-2 and ArchAgent also report (`docs/status.md`, decisions).
  - With prefetchers on, the LLC sees prefetch requests, which a policy can treat differently.
  - The access stream would then depend on the policy (M2's limits).
- **Multi-core mixes.** ArchAgent v2's policy won on one core but lost by about 1.5% to the prior champion on several.

**Class:** none for the search; each is a report on finalists.

### E11. Put hardware cost in the fitness

**Why:** CacheFit's Fit-MPPPB used 60.3% less storage with 1.1% higher IPC. ArchAgent v2 rejects over-budget designs at compile time.

**What:**
- **As a gate:** reject over-budget designs, through G1's build step and M6's state-size function.
- **As an objective:** a fitness version with a cost term.

**Needs:** M6.

# M. Measurement and diagnostics (results unchanged)

### M1. Keep more of ChampSim's output in the records

**Status: the table is built (2026-12-11).** `evaluator.run_stats` reads every stored run's counters into `$AFAR_RESULTS/analysis/run-stats-v1.jsonl`. The records themselves are unchanged (`docs/score-noise.md`).
- **First finding:** LLC load misses explain IPC far better than demand MPKI, which adds RFO misses to them.
  - On gcc, R² over mj1's behaviors is 0.74 against 0.40.
  - On milc, 0.57 against 0.26.
  - With miss latency and writebacks added, gcc reaches 0.89.
  - On cactusADM, load misses also order Mockingjay's IPC under the four placement seeds, where demand MPKI doesn't.
- **What's left:** records version 2 in the evaluator, keeping load and RFO misses apart.

**Why.** A candidate's fitness is one number, and the records add only LLC demand MPKI and hit rate per trace. None of this says which misses a policy removed, or whether they stalled the core.
- **Misses differ in cost.** One overlapped with other misses costs little; one the core waits on (pointer chasing in mcf) stalls retirement. Qureshi et al., "A Case for MLP-Aware Cache Replacement" (ISCA 2006), builds replacement on that difference.
- **Hit rate can mislead.** CacheForge reports that many of its highest-hit-rate policies gave lower IPC than the baselines (`research_notes/Policy comparison beyond IPC/sources.md`).
- **On gcc, milc and cactusADM, MPKI explains IPC poorly** (§4). Writebacks (18–32% of LLC accesses on the heavy traces) and miss latency are candidates, and both are already on disk.

**What:** records version 2 in `evaluator/results.py`. It keeps, per trace:
- LLC and L2 hits, misses and merged misses by access type
- writebacks
- the average miss latency
- DRAM row-buffer hits

**Cost:** no new simulation. It can be computed for all 861 evaluation directories on `crc2-evolve-v1` (276 MB; mj1's and the earlier campaigns') and for the baselines.

### M2. Build the LLC access-stream replay

**The design (not built):**
- **Record** each trace's LLC request stream once.
- **Replay** a candidate's hooks against it in a small C++ harness that includes the candidate's header. That takes seconds to minutes per candidate, against about 3.5–5 CPU-hours for a timed evaluation.
- **Why it's sound:** with one core and no prefetchers, the stream from L2 to the LLC depends almost entirely on L1 and L2, not on the LLC's policy, apart from timing effects such as MSHR merges.
- **A recorder may not need a patch.** At 410cee6, ChampSim calls the policy's update hook on every LLC lookup, hits and misses alike (misses with `way == NUM_WAY`; `docs/status.md` issue 17). So a logging copy of LRU, built as an ordinary module, would see the stream in lookup order.
- **Sources:** `research_notes/LLC policy and evolutionary search metrics/llc_oracle_behavioral_metrics.md` (Q3). Parrot's repository shows a recorder made by patching ChampSim.

**Checks before trusting it:**
- **Policy independence:** record the stream under LRU and under Mockingjay, and measure how far the two differ.
- **Agreement with ChampSim:** replay MPKI against ChampSim's MPKI, per trace, for the built-ins and Mockingjay.

**Limits:**
- **No IPC.** The replay gives hits and misses, so criticality (M4) still needs ChampSim.
- **No prefetchers.** A prefetch configuration (E10) would make the stream depend on the policy.
- **One placement per recording.** The stream carries physical addresses, so a recording fixes one page placement (E3) in two ways.
  - **Which LLC set each line uses.**
  - **Which accesses reach the LLC at all,** because the L2's 1024 sets are physically indexed too (bits 6–15).

  **What the replay escapes:**
  - **Placement that differs by candidate:** every candidate replays the same addresses.
  - **Layout's effects after the LLC,** on DRAM timing and miss cost. On cactusADM these move Mockingjay's IPC by 3.9% between two seeds with the same miss rate.

  **What it keeps:** layout's effect on miss counts. Mockingjay's MPKI spread over four seeds averages 3.55% per trace.

  **The fix is cheap:** record each trace once per seed, an LRU-cost run of about 5 CPU-hours per seed at 20M + 50M, then replay every candidate under every seed. Relabelling one recording's pages to fake new layouts would get the LLC sets right but not the L2's filtering, so it would need checking against real recordings.
- **Size:** at 20M + 50M the 14 traces' LRU demand MPKIs sum to 266.9, so about 13 million demand misses across the 50M windows, plus hits and writebacks.

**Why it's the hub.** Most ideas that need a fast, policy-specific signal need it:

| Idea | What it uses the replay for |
|---|---|
| M3 | metrics |
| G2 | unit tests, through the same hook driver |
| G11 | the objective for constant tuning |
| G12 | ranking many replies |
| F3 | Belady feedback |
| F5 | a behavior fingerprint |
| G17 | a reward in seconds |

**First step:** build the recorder, then check the replay's MPKI against ChampSim's for the built-ins.

### M3. Report replay metrics: reuse distance, the gap to Belady, miss classes

With M2, the replay can report more than whether each access hits:
- **MPKI and hit rate, by access type,** in ChampSim's terms. Comparing them with ChampSim's own numbers is also the replay's fidelity check.
- **Reuse distance:** each access's stack distance (global and per set), its histogram per trace, and the policy's hit rate per distance bucket.
  - This shows whether a policy keeps the lines whose reuse lies just beyond the cache's capacity, which is where replacement can win.
  - Mockingjay predicts per-set reuse distances because global ones vary too much (research notes, Q2).
- **The gap to OPT.** Belady's policy on the same stream gives (misses under LRU − misses under the policy) / (misses under LRU − misses under OPT): the share of the possible gain a policy captures, and how often its victims agree with OPT's.
- **Miss classes:**
  - **Compulsory, capacity and conflict misses** (the 3C model, Hill and Smith 1989) come from a fully associative LRU cache of the same size.
  - **"Replacement misses"** are the ones OPT would have hit.
- **Misses by PC:** the load instructions that miss most, per trace, and how a candidate changes them.
- **Distance between policies:** per-access hit/miss vectors compared by Jaccard similarity or Cohen's kappa. That's a finer behavioral distance than per-trace cycles (`docs/campaigns.md` §9), and it could feed the duplicate screen.

**Use:** diagnostics first, to explain why a finalist wins or loses. Later, as feedback (F3) or a fitness feature, each an A/B lever.

### M4. Measure miss criticality in a diagnostic build

**What:** whether a miss stalled retirement.

**How:**
- **What exists:** ChampSim's `RETIRE` event listener (`src/ooo_cpu.cc:708`, loaded with `--listeners`) sees each cycle's retired instructions. That gives stall cycles, but not their cause.
- **What's missing:** blaming a stall on an LLC miss needs the load's miss status at the ROB head, which likely means a small ChampSim patch.

**Rule:** that patch changes the binary, so it belongs in a separate diagnostic build, never the scoring build. The evaluator ties scores to a ChampSim commit and compiler (contract §4).

**Where to look first:** gcc, milc and cactusADM, where MPKI fails to explain IPC (§4).

### M5. Report results by 10M segment

**Status: built (2026-12-11).**
- **The table:** the run-stats table keeps every run's timeline.
- **The command:** `python -m evaluator.run_stats --compare A B` gives A's speedup over B per trace and per 10M segment (`--segment N` for other sizes).
- **Left:** putting it in F1's report.

**What:** IPC per 10M-instruction segment, for each trace and candidate, against the parent and the seed.

**Why:**
- **It separates steady gains from phase-bound ones.** cactusADM's gain sits in one stretch of the trace, roughly instructions 30M–110M (`docs/trace-calibration.md` §5).
- **It feeds other ideas:** F1's report, and the choice of windows in E6 and E7.

**Cost:** none. Every run's log already prints a heartbeat every 10M instructions, with cumulative instructions and cycles.

### M6. Compute a policy's state size

**Today:** the finalists' 46.5–47.5 KB, against the 48 KB budget, was checked by hand (`docs/status.md`, "How a campaign is measured").

**What:** a function that computes a policy's state size from its declarations.

**Use:**
- G1's budget gate, a `static_assert` at build time, as ArchAgent v2 does for prefetchers
- E11's cost term

# F. Feedback: what the model is told

### F1. A per-trace evaluation report instead of "Mixed results"

**Why.** The model never sees its parent's per-trace results, and the "Outcome" label is "Mixed results" for 1,974 of 2,058 history entries (§3).

**What the model would see**, here for mj1's best candidate against the seed:

```
Evaluation (14 traces, 20M warmup + 50M instructions each). IPC change against the seed, Mockingjay.
Overall: 1.11922 geomean speedup over LRU (seed 1.11744), +0.16%.
Ahead on 5 traces, behind on 8. cactusADM alone carries more than the whole gain: without it, 0.07% below the seed.
Trace       What it tests                    IPC vs seed   LLC MPKI         Hit rate
cactusADM   LRU gets no hits                 +3.22%        6.56 -> 6.43     27.4% -> 28.8%
soplex      mixed reuse, heavy traffic       +0.58%        21.69 -> 21.58   38.2% -> 38.5%
astar       recency-friendly guard           +0.48%        1.13 -> 0.94     34.3% -> 45.4%
...
xalancbmk   low traffic, recency-friendly    -0.33%        2.00 -> 2.02     36.0% -> 35.4%
GemsFDTD    mixed reuse, heavy traffic       -1.19%        20.81 -> 21.03   24.8% -> 23.9%
```

**The design:**
- **Who gets a report.** The parent gets the full report, against its own parent and against the seed. Each program in "Previous Attempts" gets a one-line summary: traces up and down, the largest change, and how concentrated the gain is.
- **Sort order.** Rows sort by change, worst first, so the "5 worst" form is a cut of the same table.
- **Optional columns,** once they exist: writebacks (M1), and whether a gain is steady or one phase (M5).
- **Drop the timings from what OpenEvolve sees** (`build_seconds`, `run_seconds`), and keep them in the records. This alone makes the "Outcome" label meaningful. It doesn't change selection, which uses `combined_score` (the prompting doc's change 1).
- **The detail level is a setting:** minimal, the 5 worst, or all 14 rows. That matches the mixed evidence in §3.

**How it plugs in:**
- `campaign.generate` builds the report from the parent's stored per-trace records and the seed's, and passes it as a template placeholder.
- The evaluator and its records don't change.
- A new prompt profile and the generation strategy (I1) name the report's version.

**Cost:** no simulation, and a few hundred tokens per prompt.

**Test:**
- A replay can show whether replies name and target the reported weak traces.
- Whether that raises Improving? needs a campaign, as the prompting doc's change 7 does: about 2,700 CPU-hours at the baseline's size.

**Fit:** high.

### F2. Describe what each trace tests

**What:** a short description of each trace in the system message: what it stresses, and what it rewards or punishes. §4's last column is a first draft.

**How:**
- **Generated, not hand-written.** A script would generate the descriptions from the manifest's baseline records, so their numbers change with the manifest.
- **Tied to its manifest.** The prompt profile's `requires` ties the descriptions to their experiment.
- **Paired with F1:** the report's "What it tests" column is the same text, shortened.

**Cost:** a few hundred tokens, once per prompt.

### F3. Show wrong evictions against Belady

**What:** from M3's comparison with OPT, tell the model where its policy goes wrong. For example: "on GemsFDTD, most of your wrong evictions come from three PCs whose lines OPT keeps".

**Precedent:**
- Hawkeye and Glider train their predictors on OPT's decisions.
- MELC's "explain" step reports mistakes against Belady on 256 sampled sets.

**Why it's promising:** it's the most domain-specific signal there is, and it says what to change, not just what got worse.

**Needs:** M2 and M3.

### F4. Ask for a hypothesis and a per-trace prediction

**What:** each reply states its expected effect per trace, for example "more hits on the thrashing traces; may cost astar". F1's report then shows the prediction beside the result.

**Test it offline first.**
- Ask for predictions in a replay of mj1's prompts, and compare them with the recorded outcomes of the same parents' children.
- If they do no better than chance, the model's reasoning about traces is decoration, and that's worth knowing before building on it.

**Cost:** a template change and a parser.

### F5. Send back replies that behave like their parent

**What:** a reply that behaves like its parent goes back to the model before any CPU evaluation: "same decisions as the parent; change what the policy decides". It's G1's repair loop, aimed at Novel? instead of Valid?

**Precedent:** ThetaEvolve penalizes repeats of strong programs.

**Needs:** M2, for a behavior fingerprint in seconds.

# G. Generation: how candidates are made

### G1. Compile, check and repair before evaluation

**Today:**
- The static and syntax checks run first in each CPU evaluation task (`champsim_ipc.build`).
- The error reaches the model only if the failed program becomes a parent, and it never does, since it scores 0 (`docs/status.md`, issue 4).
- So no reply ever sees its own compiler error. OpenEvolve 0.4.0's worker makes one LLM call per iteration, and our adapter copies it.

**The one accidental path, measured in mj1:**
- A failed program stays in the database with score 0, and the random part of sampling can pick it as a parent.
- That happened in 18 of 1,050 prompts. 14 of them showed the parent's error text, through `include_artifacts`.
- All 18 children built and ran, but 16 of them scored exactly the seed's fitness or an earlier best-so-far (1.118045, 1.118804, 1.119220). They dropped the failed idea and went back to code shown elsewhere in the prompt.
- So it isn't repair, and it shows the main risk: a "fix" that deletes the new idea.

**Why it's cheap:**
- The checks exist: `static_checks.static_problem` and the hook-checking `syntax_check` in `evaluator/policies/compile_only.py`.
- They're fast: in mj1 the syntax check took a median of 1.8 s, and a full build 9.6 s.
- GPU nodes have the system g++ 11.5 (`docs/llm-serving.md`) and see the ChampSim tree on NFS.

**The design.** Everything runs inside the generation job, after the batch returns:
1. **Check each parsed reply.** Run `static_problem` and `syntax_check` on the job's 4 CPUs: about 20 s for 42 replies.
2. **Send the failures back.** Each failed reply gets a repair turn: the conversation so far, the compiler's first errors (at most 4 KB), and "fix only these errors and change nothing else" (MOSAIC's "FIX COMPILATION ONLY").
   - All repairs go out as one batch.
   - Up to k rounds: DeepEvolve allows 5, MOSAIC 4, MELC 2.
3. **Check the repaired reply for copies again.** A repair that reverts to the parent is a copy.
4. **Optionally, build it.** A full build (median 9.6 s) catches link errors, and can enforce the state budget with M6.
5. **Optionally, smoke-run it.** A short ChampSim run on a slice of one trace, built with `-D_GLIBCXX_ASSERTIONS`. It would catch:
   - mj1's runtime failures: `std::bad_alloc`, `std::out_of_range`, ChampSim's `handle_fill` assertion (`src/cache.cc:181`) and a double free
   - the out-of-bounds write behind issue 17

   A slice of a few million instructions should take under a minute to a few minutes per candidate, on the generation node's 4 CPUs or as the first step of the CPU task. That needs measuring.

**Records:** each entry keeps its `turns`, and a candidate records how many repairs it took.

**What it could gain in mj1:**

| | mj1 | If about 70% of build failures are fixed |
|---|---|---|
| Replies that failed to compile or broke the block rules | 68 (65 + 3) | about 20 |
| Valid replies | 899 of 1,050 (85.6%) | about 945 (about 90%) |

- **The 70% is borrowed from other systems.** DeepEvolve's debugging agent raised the share of programs that ran from 0.13 to 0.99 on one task, and from 0.19 to 0.49 on another. MOSAIC reports similar rates, which I couldn't check against its text.
- **A smoke run could recover up to 20 more,** the runtime failures.
- **It would save little CPU,** since build failures already die within seconds of starting. The gain is more candidates reaching evaluation per generation.

**Cost:** at mj1's failure rate, about 3 repair requests per generation of 42, a few GPU-minutes. The job runs 1–3 min longer on an H100, more on an A100.

**Risks:**
- **A repair can delete the new idea instead of fixing it.** Count copies and lines changed after each repair.
- **Resampling might do as well.** Olausson et al. found that self-repair gains less than drawing fresh samples at equal cost. So the arm to beat is "send the failed request again".
- **GPU and CPU nodes may run different g++ builds.** That's harmless: the check on the GPU node is only a gate, and the scoring build on the CPU nodes still catches anything that slips through.

**First test (GPU only):** replay mj1's 65 compile failures with their errors (the prompting doc's change 2). Measure:
- how many it fixes
- how many become copies
- how many lines change

Then compare a repair arm with a resample arm on the same failures.

**Fit:** high. Gate, repair loop, records and self-test are one moderate change to `campaign.generate` and `oe_adapter`.

### G2. Test policies on synthetic access patterns

**What:** micro-traces with known right answers, run through M2's hook driver in milliseconds:

| Test | What it checks |
|---|---|
| A loop slightly larger than the cache | LRU gets 0% hits; a good policy keeps part of the loop |
| A scan mixed with a hot set | Scan resistance |
| A recency-friendly stream | Must not lose to LRU, as Mockingjay does on astar |
| Interleaved writebacks | `WRITE` is never bypassed |
| Misses with `way == NUM_WAY` | No per-way state is indexed with it (issue 17) |

**Use:**
- **A gate** in G1.
- **Readable feedback,** such as "fails scan resistance".

**Needs:** only M2's harness, not the recorded streams.

### G3. Review replies against the rules

**What:** a second call checks each reply against the rules before it runs:
- state-budget arithmetic
- no look-ahead
- no per-way state indexed with `way == NUM_WAY` (issue 17)
- never bypassing a `WRITE`
- no aging by cycles, which warmup's compressed clock distorts (E2)

**Cost:** one extra call per reply.

**Fit:** with G1, as one more turn before the gate. Where a rule can be checked mechanically (G2, M6), the check beats the review.

### G4. Predict outcomes with an LLM critic

**What:** from the diff, predict "same behavior as the parent" or "improves", and drop predicted copies of behavior before simulation.

**Evidence:**
- LLMs as surrogate models are preliminary (LAEA 2024; a meta-surrogate, 2026).
- There's nothing yet for program search.

**First test, offline:** mj1's 899 valid replies have known outcomes, so the critic can be scored on them. Use it only if it drops copies of behavior with few wrong rejections.

### G5. Reason before coding

Two forms, smallest first:
- **Idea first, in one call.** The template asks the reply to state a hypothesis and the mechanism it changes before the code. That's a new prompt profile, with no code needed (the prompting doc's idea-first change).
- **A thinking-on planning turn.**
  - Thinking mode decides what to change and why, then a thinking-off turn writes the code.
  - It needs a model profile with a larger `max_tokens`. Thinking mode is already a lever (`docs/levers/generation/model.md`).

**Test:** a replay arm, judged by distinct compiling replies and then new behaviors on bzip2 + soplex.

### G6. Plan a list of ideas per generation

**What:**
- **One planning call per generation.** At the start of each generation job, it reads the islands' top programs and the last generation's results.
- **N distinct ideas.** It returns N ideas, each tagged with its mechanism family, and request i gets idea i through a placeholder.
- **A fallback.** Without a usable plan, the generation falls back to today's prompt.
- **Precedent:** the team's idea-list plan, EoH, SeaEvo, MappingEvolve and LoongFlow.
- **The same server plays every role:** planner, implementer and reviewer are prompts on it.

**Evidence: weak to moderate, and reported by the authors.**
- MappingEvolve, a Planner on top of an OpenEvolve Evolver, scored about 11.5× direct OpenEvolve on one logic-synthesis task, with DeepSeek-V3.
- LoongFlow reports up to 60% better "evolutionary efficiency" than OpenEvolve and ShinkaEvolve.
- None of DeepEvolve, MOSAIC, CacheFit or ArchAgent v2 ablates planning alone.

**Fit:** high. The generation job already sees the whole generation before it sends anything, and a generation of 42 (14 per island) is a natural unit for a plan. It needs a planning prompt, a JSON parser, the assignment and records.

**Risks:**
- **Plan quality** from a 27B model with thinking off. A planning call could turn thinking on by itself (G5).
- **The parrot problem:** plans drift toward the canon (MOSAIC).
- **A serial step:** the plan comes before the batch, which adds minutes.

**First test:**
- Replay mj1's recorded parents with a plan arm against no plan.
- Compare distinct programs and the compile rate, then screen the distinct compiling replies on bzip2 + soplex for new behaviors.
- Judge by novelty per reply, not by fitness.

### G7. Keep a campaign memory of lessons

**What:**
- **A summarizer at each generation start.** It updates a memory file from the previous generation's results: per-trace changes, behaviors and failures.
- **A typed memory:** principles, don'ts, knobs and open questions.
- **The planner (G6) reads it.**
- **It lives in the campaign directory,** so a resumed campaign keeps it, and it's recorded.

**Evidence:**
- **CacheForge, CacheFit and MOSAIC** keep typed memories; all three are from NCSU. MOSAIC's memory moved a latency target from 509 to 284 ps, and removing it reversed that.
- **LoongFlow and ReEvo** do something similar.
- **DeepEvolve** keeps research questions.

**Fit:** high: G6's machinery plus the summarizer.

**First test, offline:** build the memory from mj1's records, then a replay arm.

### G8. Give research context as cards

Since the nodes are offline, it can take three forms.

**(a) A static digest in the system message.**
- A map of mechanism families, the signals they use and their state cost (the prompting doc's change 6).
- Text only.

**(b) A curated corpus, staged on coe-hpc1.**
- **Cards:** one per paper, each with the idea, its signals, its state budget, its reported gain, its pitfalls and a short sketch against our hooks. Candidates: Belady/OPT, DIP, RRIP/DRRIP, SHiP/SHiP++, SDBP, perceptron reuse prediction/MPPPB, Hawkeye, Glider, Mockingjay, RLR, CHROME, PARROT.
- **A context profile:** the corpus becomes one, immutable and recorded by its sha256.
- **How a request gets its 1–2 cards:**
  - sampled at random, as AlphaEvolve samples prompt components
  - chosen by the planner (G6)
  - matched by keyword or BM25 against the losing traces' diagnostics

  Keyword retrieval needs no model. Embeddings could come from a small embedding model served in the same job.

**(c) Live deep research,** as DeepEvolve does.
- **Where it could run:** only on coe-hpc1, through an outside API, with its output staged as a file.
- **Why it stays out of the loop:**
  - It would send project details to an outside service, which needs your approval.
  - It would break the local-model reproducibility the runs rely on.
- **Its place:** a tool for writing the corpus in (b), not a step in the loop.

**Evidence, for and against:**
- **For:** DeepEvolve's research stage raised the best score from 0.797 to 0.815 and from 2.735 to 2.981 on two tasks, single runs with the seeds not stated. ArchAgent v1's prompts included literature.
- **Against:**
  - MOSAIC's "parrot problem": repeated proposals grow more like SHiP++, RRIP and Hawkeye.
  - Agentic Architect's searches kept converging to Mockingjay's ETR, so it banned ETR in the prompt.
  - Telling the model about known policies may pull it toward them.

**Token budget.**
- A card is about 500–1,000 tokens, so one or two fit beside an 18,000-token prompt within 65,536 − 14,336.
- On A100s, they'd lower the number of requests that fit at once.

**Fit:**
- **Mechanically high** for (a) and (b).
- **The risk is scientific,** so measure novelty.
- **The main cost is people's time:** writing 20–30 good cards.

### G9. Cross over distant parents

**What:** when an island stalls, add a second parent from another island or behavior, and ask the model to combine one mechanism from each.

**Evidence:**
- **MOSAIC:** removing its stall-triggered crossover cost 7.8 points of hit rate on search and 21.8 held out (47.9 → 26.1). That's the largest effect any of these papers ablates.
- **Ours:** mj1's improving replies already took 40% of their lines from programs in the prompt.

**Fit:** high: a second `sample` call and a placeholder.

**First test:** replay mj1's parents paired by behavior distance.

### G10. Compose complementary behaviors with set dueling

**Why.** mj1's behaviors are good on different traces. Upper bounds at 20M + 50M:

| Upper bound (mj1's 193 behaviors) | 14 traces | 12 traces (no cactusADM or gcc) |
|---|---|---|
| Best single behavior | +0.16% | +0.045% |
| The better of the best pair, per trace | +1.12% | +0.31% |
| The best behavior, per trace | +1.81% | +0.96% |

**What:**
- **The mechanism:** set dueling (DIP, DRRIP) picks between two policies at run time, with a few leader sets and a counter.
- **How we'd use it:** a G9 crossover prompt aimed at "combine A and B with set dueling", with pairs chosen from the records for complementary per-trace profiles.

**Caveats:**
- **These are hindsight bounds.** Set dueling chooses per phase, not per trace, so it can do better or worse.
- **The state budget is tight.** The finalists already claim 46.5–47.5 KB of the 48, so two full policies don't fit. A pair must share structures; the seed uses 31.9 KB.
- **The 14-trace numbers lean on the two unstable traces,** so the 12-trace column is the safer guide.
- **The bounds are at the search length and under one placement seed.** Placement alone moves Mockingjay's cactusADM speedup by 6.3 points (E3).

### G11. Tune constants with an optimizer

**Why.**
- **The model hardly ever tunes.** Of the 372 valid replies whose parent is still in mj1's last checkpoint, only 16 (4%) changed nothing but numeric constants.
- **Replacement policies are full of constants:** sampled-set counts, counter widths, thresholds and timestamp bits.

**What:**
- **Split the work:** the LLM changes structure, and an optimizer (Bayesian optimization, CMA-ES) tunes a candidate's constants.
- **Precedent:** LLaMEA-HPO hands each generated algorithm's parameters to SMAC, and reports fewer LLM queries for equal or better results.

**Needs:** a fast objective: M2's replay, or a short window.

**Risk:** tuning on a noisy score fits the noise. Tune on the replay, then confirm in ChampSim.

### G12. Generate many, check cheaply, simulate few

**What:**
- **Several replies per slot.**
- **Filters:** compile (G1), unit tests (G2) and a replay fingerprint that drops duplicate behaviors (M2).
- **A ranking** by replay hit rate.
- **Only the top k per generation reach ChampSim.**

**Precedent:** AlphaCode filters thousands of samples by tests and clusters them by behavior.

**Needs:** M2.

**Why it fits:** it spends cheap GPU time to save dear CPU time.

### G13. Edit with diffs

**What:** search/replace edits instead of full rewrites. This is OpenEvolve's diff mode, or 0.4.1's mix of rewrites and diffs (`full_rewrite_probability`).

**Why:** shorter replies, and fewer accidental changes.

**Evidence:** the 7B model ignored the diff format (R6). The 27B is untested.

**Test:** a replay arm.

### G14. Let the model fetch context with tools

**What:** tools the model calls in place of a pre-filled prompt:
- a past program's code or per-trace results
- a paper card
- a trace's statistics
- the ChampSim header
- compile, and a short simulation

Prompts could shrink from four full programs, 87% of today's median prompt, to a summary plus what's fetched.

**Evidence:**
- **AgentDiscover** (Oct 2026; I read only its abstract) claims better scores at lower cost, with Claude Opus 5. A 27B agent is untested.
- **EvoTrace:** about 30% of the lines added during search were byte-identical re-additions of deleted ones, a cycle an agent with memory might avoid.

**Needs:** vLLM's tool calling for Qwen (`--enable-auto-tool-choice` with a tool-call parser; not tried here). A request becomes a session.

**Fit:** low to medium. Try it after G1 and G6, if they plateau.

### G15. Evolve designs instead of code

**What:** evolve a short structured design (YAML), and have a separate call translate it to C++.

**Evidence:**
- **MELC** (a hackathon repository): one run, +0.47% over Mockingjay on its training traces, none held out. 197 of 246 proposals were refused, 158 of them for a formatting rule.
- **SeaEvo and EoH** evolve ideas beside code.

**Why it fits our prompts:** four programs make up 87% of a median-length prompt.

**Fit:** medium to low. It needs a second representation, a translator, and records for both.

**First step:** translate mj1's distinct behaviors into designs offline, to see whether designs separate behaviors.

### G16. Optimize the prompts automatically

**What:** GEPA, or AlphaEvolve's meta-prompts evolved alongside the programs.

**Evidence:**
- "Let the Barbarians In" ran GEPA on 10 systems tasks.
- In AlphaEvolve's ablations, evolving the meta-prompt brought a significant improvement.

**Needs:** replay arms that score novelty (I1).

### G17. Train the model on the campaign's rewards

**What:** learning at test time: train the local model on the campaign's own rewards.

**Evidence:**
- **ThetaEvolve** (ICML 2026): an 8B model set new best-known bounds on two AlphaEvolve problems.
- **TTT-Discover** reports more.

**Fit:** low for now. A reward costs about 3.9 CPU-hours; only M2's replay would give one in seconds.

# S. Selection and diversity

### S1. Count traces improved as a MAP-Elites dimension

**What:** a feature dimension, the number of traces improved over the seed by more than 0.1%, returned by the evaluator through `summary_to_result`.

**Why:**
- **It rewards broad gains** over one-trace gains (E9).
- **It ties the grid to behavior.** OpenEvolve's grid ignores behavior today: its cells use code length and text difference (`feature_dimensions` defaults to `complexity` and `diversity`; `configs/search/champsim-rewrite-v1.yaml` keeps them).

**First step:** re-rank mj1's behaviors offline, with E9. **Done (2026-12-11):** as a ranking, "traces up" agrees least with today's (Kendall τ 0.66). Its top behaviors gain on 7 traces, though one of them loses 0.38 log points on average, so it needs the mean beside it (`docs/score-noise.md` result 4).

**Class:** changes results (selection).

### S2. Use LLM categories as a diversity signal

**The idea.** Ask an LLM to label each candidate with categories from a fixed list, for example:
- **insertion:** most recent, least recent, distant (RRIP), or bypass
- **promotion on a hit**
- **what it predicts from:** PC signature, reuse distance, frequency, or sampled sets and set dueling
- **how it ages lines:** per-set counter, global counter, or cycles
- **its state budget**

Distinct label tuples then count as distinct kinds of policy. That gives a second diversity measure beside per-trace behavior (`docs/campaigns.md` §9), and could give the MAP-Elites grid a meaningful axis.

**Why it's attractive:**
- **It runs before simulation, on the GPU only,** which is cheap next to evaluation.
- **It's readable.** "What counts as different?" was the advisor meeting's question (2026-11-14), and a label answers it in words.
- **A custom dimension must be a number the evaluator returns,** so a category would need an integer code with one bin per category.

**Why it won't get us all the way:**
- **Code says what a program means to do, not what it does.**
  - The pilot's largest behavior held 43 programs, 40 of them textually different, with a median of 81 changed lines. Their extra fields only broke ties that never arose, so every decision was the same (`docs/campaigns.md` §9).
  - A reader of the code would likely label them differently.
- **The distinctions that matter now are finer than any category.** In mj1, three behaviors held 242 of the 536 fully scored candidates, all variants of one Mockingjay lineage. They'd likely share one label, while differing by 0.05% in score.
- **Labels are noisy and depend on the model and the prompt.** They need an agreement check: two samples or two models, compared by Cohen's kappa.
- **Others' experience:** published uses are LLM-judged "same algorithm" clustering (Lee, Chon et al.) and ShinkaEvolve's novelty rejection, which embeds code and asks an LLM when two programs look alike (`research_notes/LLC policy and evolutionary search metrics/search_diversity_process_metrics.md`).

**How to try it:** as one signal in a combination, with code text, embeddings, per-trace results and replayed decisions (M3), not as a replacement for behavior.
1. **Offline first.** Label mj1's 899 valid replies, which needs no simulation. Measure how well "same labels" predicts "same behavior" and "different labels" predicts "different behavior", and how often two labelings agree.
2. **If the labels hold up,** use them as a MAP-Elites dimension, or to steer generation (for example, a prompt that asks for a category the island lacks, close to G6's assigned ideas). Either use changes results, so it's an A/B lever against mj1.

# I. Enablers

### I1. A generation run-spec part and strategy arms in the replay

**Why:**
- **A spec can't say how to generate.** Today a spec names `seed`, `model`, `prompt`, `search`, `evaluator` and `campaign` (`SPEC_KEYS` in `controller/runspec.py`). Nothing says "one call per request" versus "plan, then code, then repair".
- **The replay can only swap the model** (`controller/llm_replay.py`).

**What:**
- **A run-spec part:** `generation:`, in `configs/generation/<name>.yaml`. Without one, a run behaves as today, and `run.json` records that.
- **Strategy arms in `llm_replay`.**
- **An identity check:** with today's strategy, the prompts must be byte-identical to today's.

**What it unlocks:** with both, each generation technique becomes a profile plus one function, testable on mj1's recorded prompts with GPU time only, before any campaign.

### I2. Per-request seeds, or OpenEvolve 0.4.1

**Why:** campaigns send no per-request seed, and every generation job starts a fresh vLLM server seeded the same way. So replicate campaigns aren't independent (`docs/status.md`, issue 13), which A/B comparisons need.

**What:** either send a seed per request ourselves, or upgrade to OpenEvolve 0.4.1 (2026-11-02). 0.4.1 brings:
- per-request seeds (#559, #582)
- system messages per island (#496)
- traces of failures
- a mix of rewrites and diffs (G13)

**Cost of the upgrade:** re-check the adapter against 0.4.1's worker (`check_version` pins 0.4.0), diff the two workers, and rerun the self-tests.

### I3. Commit the analysis scripts

**Status: done for most (2026-12-11).**
- **Kept as they ran:** the trace profile and drivers, the prefix scores, the window study and the layout study's extras are in `scripts/analysis/`, with a README saying which doc numbers each produced.
- **Replaced by tested modules:** what they share is now `evaluator.run_stats`, `evaluator.score_noise` and `evaluator.robust_rank`.
- **No script yet:** the G10 composition bounds and the census of edits that changed only constants.

**What:** the analyses behind §4 and `docs/trace-calibration.md` §5 ran from scratch scripts. They become committed tools:
- the trace profile and its drivers
- the 50M + N prefix scores
- warmup cost, history bias, the accuracy-by-cost table and spread windows
- the composition bounds and the census of edits that changed only constants

**Why:** so the numbers can be reproduced, and rerun on the next campaign.

# Earlier numbering

These ideas had other numbers before 2026-12-10:

| Earlier | Now |
|---|---|
| 1. Evaluate on more instructions | E1 (rank agreement), E4 (longer search), E5 (two stages), E7 (several windows) |
| 2. Warm up longer, simulate shorter | E2 |
| 3. Classify misses and their criticality | M1, M3, M4 |
| 4. Richer metrics from an LLC access-stream replay | M2, M3 |
| 5. LLM categories as a diversity signal | S2 |
| 6. Crossover of distant parents | G9 |
| 7. A typed memory of lessons | G7 |
| 8. Evolve a design, not code | G15 |
| 9. Upgrade to OpenEvolve 0.4.1 | I2, G13 |
| 10. An LLM critic before simulation | G4 |
| 11. Novelty feedback during generation | F5 |
| 12. A coding agent as the mutation | G14 |
| 13. Learning at test time | G17 |
| 14. Hardware cost in the fitness | E11, M6 |
| 15. Automatic prompt optimization | G16 |
| 16. A per-trace evaluation report | F1, F2 |
| 17. Guard against gains on a single trace | E9, S1, F1 |
| 18. Stop clear losers early | E8 |
| 19. Per-trace window lengths | E6 |
| 20. Sampled simulation | E7 |
| §3.1 compile, test and repair | G1 |
| §3.2 search plans (a), (b), (c) | G5, G6, G7 |
| §3.3 research-paper context | G8 |
| P1–P10 | G5, G1, G14, G12, F4, G3, G13, G7, G6, G11 |
| 12a–g | F3 and M3, G10, G2, M5, M1 and F1, M6, E10 |

# Sources

Read for this work between 2026-12-09 and 2026-12-10. Where only a summary or abstract was read, the entry says so.

**Systems on LLC replacement or prefetching:**
- Mhapsekar et al., NCSU, *MOSAIC: Memory-Organized Search with Anti-Imitation Crossover* (arXiv 2611.31733, 2026-11-24)
  - Compile-repair with at most 4 tries; typed memory; crossover on stalls; the crossover ablation; the parrot problem
  - Its search metric is hit rate, which CacheForge warns can disagree with IPC
- Aslrousta et al., NCSU, *CacheFit* (arXiv 2610.10579, 2026-10-05): propose → compile → simulate → cost → gate → distill → retrieve; bounded repair; hardware cost
- MELC, `github.com/zmkzLe/MELC` (A3 CHIA hackathon): designs as YAML translated to C++, two repairs, a Belady-based explanation step; one run
- Gonzalez et al., Google, DeepMind and Berkeley, *ArchAgent v2* (arXiv 2608.09874, 2026-08-10): over-budget rejection at compile time, a database of prior runs, over 12,000 candidates

**Other LLM search loops:**
- Liu et al., *DeepEvolve* (arXiv 2510.06056, 2025-10-07): research stage, a debugging agent with a budget of about 5 tries, and both ablations
- *MappingEvolve* (arXiv 2604.26591): a Planner on an OpenEvolve Evolver. Numbers from search summaries only
- *LoongFlow* (arXiv 2512.24077): plan, execute, summarize. Numbers from search summaries only
- Farahbakhsh et al., *AgentDiscover* (arXiv 2610.05334, 2026-10-04). Abstract only
- Pelleriti et al., *What Do Evolutionary Coding Agents Evolve?* (arXiv 2605.20086): EvoTrace, edit types, re-added lines

**Learning at test time and surrogates:**
- Wang et al., *ThetaEvolve* (arXiv 2511.23473, ICML 2026)
- Yuksekgonul et al., *Learning to Discover at Test Time* (arXiv 2601.16175)
- LAEA (arXiv 2406.10675) and an LLM meta-surrogate (arXiv 2503.08301): LLMs as surrogate models

**Feedback detail (§3):**
- *Let the Barbarians In* (arXiv 2512.14806): minimal, moderate and detailed feedback, compared on one systems task. Numbers as quoted in the prompting doc
- *MoMHa* (arXiv 2609.30967), *JET* (arXiv 2609.34126) and *Lineage Is Memory* (arXiv 2610.41157). Search summaries only

**Evaluation methods:**
- Sherwood et al., SimPoint (SIGMETRICS 2003)
- Wunderlich et al., SMARTS (ISCA 2003), functional warming, and the sampled-simulation warmup literature (Eeckhout et al.)
- Racing and successive halving: Birattari et al., F-Race (GECCO 2002); López-Ibáñez et al., irace (2016); Li et al., Hyperband (JMLR 2018)

**Agent practices and cache mechanisms:**
- Li et al., *Competition-level code generation with AlphaCode* (Science, 2022): generate many, filter by tests, cluster by behavior
- Yang et al., *SWE-agent* (2024): interfaces through which agents call tools
- van Stein, Vermetten and Bäck, *In-the-loop Hyper-Parameter Optimization for LLM-Based Automated Design of Heuristics* (LLaMEA-HPO; arXiv 2410.16309, ACM TELO 2025). Abstract-level claims only
- Belady (1966) on optimal replacement; Jain and Lin, Hawkeye (ISCA 2016); Shi et al., Glider (MICRO 2019); Qureshi et al., DIP and set dueling (ISCA 2007); Jaleel et al., RRIP and DRRIP (ISCA 2010); Hill and Smith (1989), the 3C model; Qureshi et al., MLP-aware replacement (ISCA 2006)

**Tools and our own sources:**
- OpenEvolve release notes for 0.4.0 and 0.4.1 (`github.com/algorithmicsuperintelligence/openevolve/releases`)
- OpenEvolve 0.4.0's `prompt/sampler.py`: how outcome labels and focus lines are built
- ChampSim 410cee6: `src/vmem.cc` (page placement), `src/main.cc` and `src/champsim.cc` (phases), `src/ooo_cpu.cc`, `src/cache.cc` and `src/dram_controller.cc` (warmup)
- Olausson et al., *Is Self-Repair a Silver Bullet for Code Generation?* (already cited in `docs/campaigns.md` §8)
- **Our numbers:**
  - from `docs/status.md` (mj1)
  - from mj1's result records: syntax check and build times over 772 and 707 results
  - §4: from the LRU baselines, the seed's evaluation and mj1's evaluation records under `$AFAR_RESULTS`, read on 2026-12-10
  - G10 and G11: the composition bounds and the census of edits that changed only constants, from mj1's records and its last checkpoint
  - E2, E3 and E7: `docs/trace-calibration.md` §5, from the heartbeats of the calibration, baseline and finalist runs
