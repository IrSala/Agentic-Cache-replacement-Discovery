# Future work

As of 2026-12-11. These are ideas raised after the baseline campaign `crc2-evolve-mj1` (`docs/status.md`). Most are neither built nor decided. Where one has been measured or built, its row says so.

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
- **Results depend on what ran before, and on page placement.** The same instructions give per-trace results several percent apart after different histories; page placement isn't the main reason (E2). Placement is noise of its own. Changing only ChampSim's placement seed moves Mockingjay's 14-trace speedup between 11.11% and 12.13%, about six times mj1's gain (E3, `docs/layout-study.md`).
- **The score's errors are many times the gains it ranks** (`docs/score-noise.md`).
  - **On speedup over LRU:** Mockingjay's per-trace error averages 3.8 log points from the window, 3.9 from history and 1.5 from placement.
  - **On a candidate's gain over its parent:** most of the window error cancels. What's left, about 0.4 per trace and 0.2 for the suite, still exceeds mj1's gain.
  - **Placement luck is mostly shared with the parent, but not enough.** A candidate's suite gain over Mockingjay moves by 0.09 points per seed (SD), against 0.39 for Mockingjay over LRU. mj1's +0.16 doesn't survive other seeds: g15 averages −0.02 under seeds 2–4. Two broader mj1 behaviors gain under all four, but neither holds at 50M + 200M.
  - **The window is the main limit.** All seven mj1 candidates run at 50M + 200M gain in the first 50M simulated instructions and lose in every 50M after that. mj1 has no validated gain.
  - **A robust fitness would have caught it.** Dropping each behavior's best trace puts mj1's finalists below the seed, as validation did.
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
| E1 | [Measure the search score's rank agreement](future-work-details.md#e1-measure-the-search-scores-rank-agreement) | About 30 mj1 behaviors at 50M + 200M, reported per trace and per 10M segment: about 530 CPU-hours per placement seed (E3) | none |
| E2 | [Change the warmup and window split](future-work-details.md#e2-change-the-warmup-and-window-split) | **Answered from logs (2026-12-10).** 50M + 20M repeats today's wrong ranking, and at equal cost more simulation matched or beat more warmup | changes results |
| E3 | [Measure and remove page-placement noise](future-work-details.md#e3-measure-and-remove-page-placement-noise) | **Measured (2026-12-11, `docs/layout-study.md`).** Rankings hold under four seeds, but Mockingjay's suite speedup moves by about 1 point and its per-trace speedup by up to about 6%. Between Mockingjay and its variants, most layout luck cancels, but one seed still leaves ±0.18 on a gain (`docs/score-noise.md`, result 6). Next: rescore contenders under 3 more seeds, about 11 CPU-hours each | none, then changes results |
| E4 | [Search at a longer length](future-work-details.md#e4-search-at-a-longer-length) | After E1. About 3.75× the CPU per candidate | changes results |
| E5 | [Score in two stages](future-work-details.md#e5-score-in-two-stages) | After E1. About 40–75 CPU-hours per generation on top of mj1's 107 | changes results |
| E6 | [Give unstable traces longer windows](future-work-details.md#e6-give-unstable-traces-longer-windows) | E1's per-trace agreement chooses the traces | changes results |
| E7 | [Score several windows per trace](future-work-details.md#e7-score-several-windows-per-trace) | Research-grade. Spread windows halve the per-trace error, but cost 1.7–2× the validation length | changes results |
| E8 | [Stop clear losers early](future-work-details.md#e8-stop-clear-losers-early) | Replay mj1's records under stopping rules: no simulation | changes results, offline first |
| E9 | [Use a fitness robust to one-trace gains](future-work-details.md#e9-use-a-fitness-robust-to-one-trace-gains) | **Re-ranked (2026-12-11, `docs/score-noise.md`).** Dropping each behavior's best trace, or doubling losses, puts all five finalists below the seed, as 50M + 200M did. No behavior stays clearly above it | changes results, offline first |
| E10 | [Check generality](future-work-details.md#e10-check-generality) | Held-out traces, prefetchers on, multi-core, on finalists only | none |
| E11 | [Put hardware cost in the fitness](future-work-details.md#e11-put-hardware-cost-in-the-fitness) | After M6 | changes results |

### M. Measurement and diagnostics

| ID | Idea | First step | Class |
|---|---|---|---|
| M1 | [Keep more of ChampSim's output in the records](future-work-details.md#m1-keep-more-of-champsims-output-in-the-records) | **Table built (2026-12-11):** every stored run's counters (`evaluator.run_stats`). LLC load misses explain IPC where demand MPKI doesn't (gcc R² 0.74 against 0.40). Left: records version 2 | none |
| M2 | [Build the LLC access-stream replay](future-work-details.md#m2-build-the-llc-access-stream-replay) | Build the recorder, then check the replay's MPKI against ChampSim's. **The hub:** M3, G2, G11, G12, F3, F5 and G17 need it | none |
| M3 | [Report replay metrics: reuse distance, the gap to Belady, miss classes](future-work-details.md#m3-report-replay-metrics-reuse-distance-the-gap-to-belady-miss-classes) | After M2 | none |
| M4 | [Measure miss criticality in a diagnostic build](future-work-details.md#m4-measure-miss-criticality-in-a-diagnostic-build) | A patch in a build kept apart from scoring; gcc, milc and cactusADM first | none |
| M5 | [Report results by 10M segment](future-work-details.md#m5-report-results-by-10m-segment) | **Built (2026-12-11):** `run_stats --compare` gives per-trace and per-segment speedups between any two runs | none |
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
| S1 | [Count traces improved as a MAP-Elites dimension](future-work-details.md#s1-count-traces-improved-as-a-map-elites-dimension) | **Re-ranked with E9 (2026-12-11).** It agrees least with today's ranking (τ 0.66), and needs the mean beside it | changes results, offline first |
| S2 | [Use LLM categories as a diversity signal](future-work-details.md#s2-use-llm-categories-as-a-diversity-signal) | Label mj1's 899 valid replies and test the labels against behavior: GPU only | none offline; changes results if used |

### I. Enablers

| ID | Idea | First step | Class |
|---|---|---|---|
| I1 | [A generation run-spec part and strategy arms in the replay](future-work-details.md#i1-a-generation-run-spec-part-and-strategy-arms-in-the-replay) | Identity check: today's strategy must give byte-identical prompts | none |
| I2 | [Per-request seeds, or OpenEvolve 0.4.1](future-work-details.md#i2-per-request-seeds-or-openevolve-041) | Diff 0.4.0's worker against 0.4.1's | none |
| I3 | [Commit the analysis scripts](future-work-details.md#i3-commit-the-analysis-scripts) | **Done (2026-12-11), `scripts/analysis/`,** except the G10 bounds and the constants census | none |

## The order

Generation and evaluation share one bottleneck: the search score doesn't yet track longer runs at Mockingjay's level. So offline work comes first, then what makes the score trustworthy, then campaigns.

0. **Offline, no simulation.**
   - **Done (2026-12-11; `docs/score-noise.md`):**
     - M1's table, M5's segment comparison and I3's scripts
     - E9's and S1's re-rankings
     - the per-trace error budget
   - **Still to do:** E8's stopping rules replayed on mj1's records, G4's critic scored on them, and I1 so that generation strategies can be replayed.
1. **Make the score trustworthy.**
   - **E3's layout study: done** (64 CPU-hours; `docs/layout-study.md`). Placement moves Mockingjay-like scores by more than mj1's gain, so scores need several placement seeds.
   - **Four mj1 candidates under seeds 2–4: done** (45 CPU-hours; `docs/score-noise.md`, result 6). g15's gain averages −0.02 over those seeds. One seed leaves ±0.18 on a gain over Mockingjay; four leave ±0.09.
   - **The two broad gains at 50M + 200M: done** (30 CPU-hours; result 7). Neither held: −0.13 and −0.25. All seven mj1 candidates run at that length gain only in the first 50M simulated instructions.
   - **Next, E1** at 50M + 200M, per trace and per 10M segment, with E9's robust rankings beside it. It should report agreement on each candidate's gain over the seed, not only on speedup over LRU. Its 530 CPU-hours were for one seed. Four seeds at the search length cost about 15 CPU-hours per candidate, so it can run fewer candidates with more seeds. Its main question is now which window predicts the longer run.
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
- E3 decides how E1 is read. Per-trace results from one placement seed can't separate Mockingjay-like candidates by less than about 1–6%, depending on the trace.
- M2 feeds seven other ideas. M3, F3 and S2 all try to tell policies apart beyond per-trace cycles (`docs/campaigns.md` §9).
- G6, G7 and G8 share a planner. G9 and G10 share a crossover prompt.

## Already recorded elsewhere

| Item | Where |
|---|---|
| Re-run finalists with `-D_GLIBCXX_ASSERTIONS` before quoting a number (issue 17) | `docs/status.md`, open issues |
| One task per (candidate, trace), overlapping generations, a GPU kept on. mj1 measured 86% efficiency, above the 80% trigger for per-trace tasks, and generation jobs held a GPU for 27% of its active wall time, past the 25% mark for keeping one on | `docs/campaigns.md` §8 |
| Several seeds, one per island; porting and checking Hawkeye first | `docs/levers/selection/starting-programs.md` |
| Thinking mode, and the 27B's behavioral novelty | `docs/levers/generation/model.md` |
