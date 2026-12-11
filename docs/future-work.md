# Future work

As of 2026-12-10. These are ideas raised after the baseline campaign `crc2-evolve-mj1` (`docs/status.md`). None is built or decided.

**How the pages divide the work:**
- **This page:** the catalog and the order.
- **The full entries** (evidence, design, cost, first test), and the background they share, are in **`docs/future-work-details.md`**, under the same IDs.
- **Measured results on simulation length and warmup** are in `docs/trace-calibration.md` §5.

When an idea becomes something a campaign can switch on, it gets a lever document in `docs/levers/`, classed by how it affects results (`docs/levers/README.md`).

## Where things stand

- **The search score can't rank the gains a campaign finds.** mj1's +0.160% over Mockingjay at 20M + 50M became 0.04% below it at 50M + 200M, and one trace, cactusADM, carried all of it.
- **No affordable length fixes that by itself.** Against the whole trace (200M + 1B):
  - every option up to the validation length is off by 1.3–4.4% on its worst reference policy, and 2.7–5.2% per trace
  - warmup costs a third as much per instruction as simulation, but at equal cost a longer warmup didn't buy accuracy
- **Results depend on what ran before.** The same instructions give per-trace results several percent apart after different histories, likely through page placement. Measuring that comes first (E3).
- **On the generation side, novelty leaks more than validity.** 85.6% of mj1's 1,050 replies were valid, but only 192 showed a new behavior.
- **GPU time is cheap and simulation dear,** about 3.9 CPU-hours per evaluation. That favors spending model calls to simulate less.

## The ideas

**Classes:**
- **none:** a report or a measurement; results don't change
- **changes results:** becomes a run-spec part, compared by A/B against mj1
- **offline first:** tested on mj1's records or by LLM replay before any campaign

### E. Evaluation: what the score measures and what it costs

| ID | Idea | First step | Class |
|---|---|---|---|
| E1 | [Measure the search score's rank agreement](future-work-details.md#e1-measure-the-search-scores-rank-agreement) | About 30 mj1 behaviors at 50M + 200M, reported per trace and per 10M segment: about 530 CPU-hours | none |
| E2 | [Change the warmup and window split](future-work-details.md#e2-change-the-warmup-and-window-split) | **Answered from logs (2026-12-10).** 50M + 20M repeats today's wrong ranking, and at equal cost more simulation matched or beat more warmup | changes results |
| E3 | [Measure and remove page-placement noise](future-work-details.md#e3-measure-and-remove-page-placement-noise) | The layout study (`docs/layout-study.md`): five policies at 20M + 50M under placement seeds 2–4, about 68 CPU-hours; prepared, not run | none, then changes results |
| E4 | [Search at a longer length](future-work-details.md#e4-search-at-a-longer-length) | After E1. About 3.75× the CPU per candidate | changes results |
| E5 | [Score in two stages](future-work-details.md#e5-score-in-two-stages) | After E1. About 40–75 CPU-hours per generation on top of mj1's 107 | changes results |
| E6 | [Give unstable traces longer windows](future-work-details.md#e6-give-unstable-traces-longer-windows) | E1's per-trace agreement chooses the traces | changes results |
| E7 | [Score several windows per trace](future-work-details.md#e7-score-several-windows-per-trace) | Research-grade. Spread windows halve the per-trace error, but cost 1.7–2× the validation length | changes results |
| E8 | [Stop clear losers early](future-work-details.md#e8-stop-clear-losers-early) | Replay mj1's records under stopping rules: no simulation | changes results, offline first |
| E9 | [Use a fitness robust to one-trace gains](future-work-details.md#e9-use-a-fitness-robust-to-one-trace-gains) | Re-rank mj1's 193 behaviors: no simulation | changes results, offline first |
| E10 | [Check generality](future-work-details.md#e10-check-generality) | Held-out traces, prefetchers on, multi-core, on finalists only | none |
| E11 | [Put hardware cost in the fitness](future-work-details.md#e11-put-hardware-cost-in-the-fitness) | After M6 | changes results |

### M. Measurement and diagnostics

| ID | Idea | First step | Class |
|---|---|---|---|
| M1 | [Keep more of ChampSim's output in the records](future-work-details.md#m1-keep-more-of-champsims-output-in-the-records) | Records version 2 from the raw JSON already on disk: misses by access type, writebacks, miss latency, DRAM row hits | none |
| M2 | [Build the LLC access-stream replay](future-work-details.md#m2-build-the-llc-access-stream-replay) | Build the recorder, then check the replay's MPKI against ChampSim's. **The hub:** M3, G2, G11, G12, F3, F5 and G17 need it | none |
| M3 | [Report replay metrics: reuse distance, the gap to Belady, miss classes](future-work-details.md#m3-report-replay-metrics-reuse-distance-the-gap-to-belady-miss-classes) | After M2 | none |
| M4 | [Measure miss criticality in a diagnostic build](future-work-details.md#m4-measure-miss-criticality-in-a-diagnostic-build) | A patch in a build kept apart from scoring; gcc, milc and cactusADM first | none |
| M5 | [Report results by 10M segment](future-work-details.md#m5-report-results-by-10m-segment) | From the heartbeats every log already has | none |
| M6 | [Compute a policy's state size](future-work-details.md#m6-compute-a-policys-state-size) | A function, then a check on the finalists' hand-counted 46.5–47.5 KB | none |

### F. Feedback: what the model is told

| ID | Idea | First step | Class |
|---|---|---|---|
| F1 | [A per-trace evaluation report instead of "Mixed results"](future-work-details.md#f1-a-per-trace-evaluation-report-instead-of-mixed-results) | A replay arm; no simulation | changes results, offline first |
| F2 | [Describe what each trace tests](future-work-details.md#f2-describe-what-each-trace-tests) | Generate the descriptions from the baselines; with F1 | changes results, offline first |
| F3 | [Show wrong evictions against Belady](future-work-details.md#f3-show-wrong-evictions-against-belady) | After M2 and M3 | changes results |
| F4 | [Ask for a hypothesis and a per-trace prediction](future-work-details.md#f4-ask-for-a-hypothesis-and-a-per-trace-prediction) | Score predictions against mj1's recorded outcomes: GPU only | changes results, offline first |
| F5 | [Send back replies that behave like their parent](future-work-details.md#f5-send-back-replies-that-behave-like-their-parent) | After M2 | changes results |

### G. Generation: how candidates are made

| ID | Idea | First step | Class |
|---|---|---|---|
| G1 | [Compile, check and repair before evaluation](future-work-details.md#g1-compile-check-and-repair-before-evaluation) | Replay mj1's 65 compile failures, repair against resampling: GPU only | changes results, offline first |
| G2 | [Test policies on synthetic access patterns](future-work-details.md#g2-test-policies-on-synthetic-access-patterns) | With M2's hook driver | changes results |
| G3 | [Review replies against the rules](future-work-details.md#g3-review-replies-against-the-rules) | A replay arm, with G1 | changes results, offline first |
| G4 | [Predict outcomes with an LLM critic](future-work-details.md#g4-predict-outcomes-with-an-llm-critic) | Score it on mj1's 899 valid replies: GPU only | changes results, offline first |
| G5 | [Reason before coding](future-work-details.md#g5-reason-before-coding) | An idea-first prompt profile, or a thinking-on planning turn, as replay arms | changes results, offline first |
| G6 | [Plan a list of ideas per generation](future-work-details.md#g6-plan-a-list-of-ideas-per-generation) | A replay arm on mj1's parents, judged by novelty | changes results, offline first |
| G7 | [Keep a campaign memory of lessons](future-work-details.md#g7-keep-a-campaign-memory-of-lessons) | Build the memory from mj1's records, then a replay arm | changes results, offline first |
| G8 | [Give research context as cards](future-work-details.md#g8-give-research-context-as-cards) | A static digest, then 20–30 cards staged from coe-hpc1 | changes results, offline first |
| G9 | [Cross over distant parents](future-work-details.md#g9-cross-over-distant-parents) | Replay mj1's parents paired by behavior distance | changes results, offline first |
| G10 | [Compose complementary behaviors with set dueling](future-work-details.md#g10-compose-complementary-behaviors-with-set-dueling) | Bounds computed: +0.96% for the best behavior per trace on the 12 stable traces, against +0.045% for the best single one | changes results, offline first |
| G11 | [Tune constants with an optimizer](future-work-details.md#g11-tune-constants-with-an-optimizer) | After M2. Only 4% of mj1's valid replies changed nothing but constants | changes results |
| G12 | [Generate many, check cheaply, simulate few](future-work-details.md#g12-generate-many-check-cheaply-simulate-few) | After M2 | changes results |
| G13 | [Edit with diffs](future-work-details.md#g13-edit-with-diffs) | A replay arm for the 27B | changes results, offline first |
| G14 | [Let the model fetch context with tools](future-work-details.md#g14-let-the-model-fetch-context-with-tools) | After G1 and G6, if they plateau | changes results |
| G15 | [Evolve designs instead of code](future-work-details.md#g15-evolve-designs-instead-of-code) | Translate mj1's behaviors into designs offline | changes results |
| G16 | [Optimize the prompts automatically](future-work-details.md#g16-optimize-the-prompts-automatically) | After I1's replay arms | changes results |
| G17 | [Train the model on the campaign's rewards](future-work-details.md#g17-train-the-model-on-the-campaigns-rewards) | After M2 | changes results |

### S. Selection and diversity

| ID | Idea | First step | Class |
|---|---|---|---|
| S1 | [Count traces improved as a MAP-Elites dimension](future-work-details.md#s1-count-traces-improved-as-a-map-elites-dimension) | Re-rank mj1's behaviors, with E9 | changes results, offline first |
| S2 | [Use LLM categories as a diversity signal](future-work-details.md#s2-use-llm-categories-as-a-diversity-signal) | Label mj1's 899 valid replies and test the labels against behavior: GPU only | none offline; changes results if used |

### I. Enablers

| ID | Idea | First step | Class |
|---|---|---|---|
| I1 | [A generation run-spec part and strategy arms in the replay](future-work-details.md#i1-a-generation-run-spec-part-and-strategy-arms-in-the-replay) | Identity check: today's strategy must give byte-identical prompts | none |
| I2 | [Per-request seeds, or OpenEvolve 0.4.1](future-work-details.md#i2-per-request-seeds-or-openevolve-041) | Diff 0.4.0's worker against 0.4.1's | none |
| I3 | [Commit the analysis scripts](future-work-details.md#i3-commit-the-analysis-scripts) | The trace profile, prefix scores, window study and composition bounds | none |

## The order

Generation and evaluation share one bottleneck: the search score doesn't yet track longer runs at Mockingjay's level. So offline work comes first, then what makes the score trustworthy, then campaigns.

0. **Offline, no simulation.**
   - M1, M5 and I3: richer records, segment reports, committed scripts.
   - E8, E9 and S1 replayed or re-ranked on mj1's records, and G4's critic scored on them.
   - I1, so that generation strategies can be replayed.
1. **Make the score trustworthy.**
   - **E3's layout study first** (about 68 CPU-hours; `docs/layout-study.md`). If placement moves per-trace results by several percent, E1 has to account for it.
   - **Then E1** (about 530 CPU-hours) at 50M + 200M, per trace and per 10M segment, with E9's robust rankings beside it.
2. **Replay arms, GPU only.**
   - **G1:** repair against resampling, on mj1's 65 compile failures.
   - **G5, G6, G8, G9 and G10** on mj1's parents. They're judged by distinct compiling replies, then by new behaviors on bzip2 + soplex.
     - About 4–6 H100-hours for all 1,050 prompts.
     - Plus about half a CPU-hour per screened reply.
   - **F1 and F2:** to see whether replies act on the report.
   - **F4:** predictions scored against recorded outcomes.
3. **Build the LLC replay (M2),** then what it unlocks: M3, G2, G11, G12, F3 and F5.
4. **A/B campaigns.**
   - **When:** on the length step 1 supports, with I2 so that replicates are independent.
   - **What:** the arms that moved Novel? in replay, F1 and F2, and E8 if its replay showed few wrong stops.
   - **Against what:** mj1, at equal generations and CPU-hours, with several replicates each.

**Later, research-grade:** E4–E7, E10, E11, G13–G17, and S2 as a selection signal.

**Why replay and offline analysis come first.**
- **Some judgments don't need the score.** Generation levers can be judged on what the replies are (Valid?, Novel?), and evaluation analyses on records we already have.
- **A campaign's search score does need it.** So any lever's effect on validated speedup is the last thing to measure, not the first.

**How the ideas connect:**
- E1 and E2 use the same kind of data: every 50M + N length comes from one 50M + 200M run's heartbeats.
- E3 decides how E1 is read, and whether any per-trace result below a few percent can be trusted.
- M2 feeds seven other ideas. M3, F3 and S2 all try to tell policies apart beyond per-trace cycles (`docs/campaigns.md` §9).
- G6, G7 and G8 share a planner. G9 and G10 share a crossover prompt.

## Already recorded elsewhere

| Item | Where |
|---|---|
| Re-run finalists with `-D_GLIBCXX_ASSERTIONS` before quoting a number (issue 17) | `docs/status.md`, open issues |
| One task per (candidate, trace), overlapping generations, a GPU kept on. mj1 measured 86% efficiency, above the 80% trigger for per-trace tasks, and generation jobs held a GPU for 27% of its active wall time, past the 25% mark for keeping one on | `docs/campaigns.md` §8 |
| Several seeds, one per island; porting and checking Hawkeye first | `docs/levers/selection/starting-programs.md` |
| Thinking mode, and the 27B's behavioral novelty | `docs/levers/generation/model.md` |
