# Trace calibration (M3)

*Done 2026-10-25.*

M3 chooses the traces and simulation lengths evolution will use. `smoke-v1` exercises the plumbing, but its one trace hardly uses the LLC, so every policy scores within 0.2% of LRU (`docs/status.md` issue 6). This page records:
- where the traces come from
- the rules for choosing traces and a length, fixed before any results
- the results and the decisions they led to

## 1. The trace suite: ArchAgent's 19 CRC-2 traces

We use the same traces as **ArchAgent** (arXiv 2602.22425), which evolved LLC replacement policies with AlphaEvolve and ChampSim:
- **The traces:** 19 memory-intensive SPEC CPU2006 SimPoints from the 2nd Cache Replacement Championship (CRC-2, 2017).
- **The admission rule:** following Mockingjay, it kept only workloads with an LLC MPKI above 1 under LRU.
- **Fitness:** the geometric mean of per-workload IPC speedups over LRU, like ours (contract §4).

```
GemsFDTD_109B  astar_163B      bwaves_1861B    bzip2_183B      cactusADM_734B
calculix_2670B gcc_13B         lbm_94B         leslie3d_1116B  libquantum_1210B
mcf_46B        milc_360B       omnetpp_340B    soplex_66B      sphinx3_2520B
tonto_2834B    wrf_1212B       xalancbmk_748B  zeusmp_600B
```

**Where they come from:**
- None of these 19 is on the DPC-3 trace server. Its 94 SPEC CPU2006 SimPoints are all different ones.
- They are in the CRC-2 Dropbox folder that ChampSim's README links as `http://bit.ly/2t2nkUj`.
- Dropbox serves that folder only as one generated zip (`CRC2_trace.zip`, 28.07 GB). Links to single files return an HTML page.

**Fetching them:** `make traces-fetch` (`scripts/traces_fetch_crc2.py`, on coe-hpc1) does this:
1. Downloads the zip once into `$AFAR_ASSETS/traces/crc2/`, on `/data`.
2. Lists every member in `configs/traces/crc2-folder-index.txt`.
3. Extracts only the 19, letting zipfile check each one's CRC-32.
4. Pins each trace in `configs/traces/crc2-archagent19.json` by sha256, size and instruction count. The instruction count is read from the xz index: uncompressed bytes / 64, the size of ChampSim's `input_instr` record.
5. Deletes the zip.

**Fetched 2026-10-25 on coe-hpc1:**
- The zip downloaded in 37 min, at 13–27 MB/s. It holds 207 members, 203 of them traces; the full list is in `configs/traces/crc2-folder-index.txt`.
- The 19 traces take 5.39 GB, from 23 MB (`calculix_2670B`) to 795 MB (`mcf_46B`).
- Each holds exactly 1B instructions, so every length below fits in every trace.
- `python -m evaluator.manifest --check configs/experiments/crc2-tiny-v1.json --verify-traces` confirms every sha256.

**One difference from ArchAgent:** we keep ChampSim's default machine model (`configs/champsim/baseline.json`) rather than the CRC-2 configuration. So we use the same traces, but absolute speedups are not comparable to ArchAgent's. A CRC-2-like configuration is a possible later lever.

## 2. Method

**Three lengths, each its own manifest** (`python -m evaluator.calibrate --plan` writes them):

| Manifest | Warmup + simulation | Role |
|---|---|---|
| `crc2-cal-L1-v1` | 10M + 10M | candidate evolution length |
| `crc2-cal-L2-v1` | 20M + 50M | candidate evolution length |
| `crc2-cal-ref-v1` | 50M + 200M | reference, and the validation length |

`--plan` also writes `crc2-tiny-v1`, with all 19 traces at 10K + 10K instructions. It's a format check: every trace must load in ChampSim and give a valid `completed` record, in seconds, before any array runs.

**Format check (2026-10-25, coe-hpc1, gcc 12.2):** `evaluate_candidate --baseline` on `crc2-tiny-v1` gave a valid `completed` record for all 19 traces, in 19 s with 2 jobs. So the 2017 CRC-2 traces load in ChampSim `410cee6` as they are.

ArchAgent gave evolution feedback from short runs (20M/50M, or up to 100M within an hour) and validated at 1B. At about 55K instructions/s on HPC3's nodes, our 50M + 200M reference already takes over an hour per run.

**Run cost depends on IPC, not just instruction count.** Two measurements of the baseline binary at 1M + 2M instructions, on coe-hpc1's Xeon E5-2660 v4 (the same CPU as HPC3's nodes):

| Trace | IPC | Speed | Peak RSS |
|---|---|---|---|
| `mcf_46B` | 0.129 | 26K instructions/s (114 s) | 117 MB |
| `calculix_2670B` | 2.94 | 217K instructions/s (14 s) | 116 MB |

Together these fit about 3.1 µs per instruction plus 4.5 µs per simulated cycle. That predicts M1's 55K instructions/s on `602.gcc_s` at IPC 0.27.

**Consequences for the calibration runs:**
- The slowest trace, mcf, needs about 13 min at L1, 46 min at L2 and 2.7 h at the reference length.
- `run_timeout_s` (2,400 / 7,200 / 25,200 s) and the arrays' `--time` (1:00 / 2:30 / 7:30) allow about 2.5× that.
- At the 10K-instruction IPCs (mean CPI about 2.4), the three arrays cost about 6 + 21 + 74 ≈ 100 CPU-hours.
- Each task asks for 1 CPU and 2 GB.

**Runs:**
- Each manifest runs as one Slurm array, `slurm/calibrate_array.sbatch`, with one task per (policy, trace) pair. That makes 4 × 19 = 76 tasks per length, each on 1 CPU.
- The policies are ChampSim's built-in LRU, SRRIP, DRRIP and SHiP, evaluated unscored (`evaluate_candidate --unscored --trace`).
- Records go to `$AFAR_RESULTS/calibration/<manifest>/builtin-<policy>/<trace>.json`.
- Every record carries the full manifest's sha256, the compiler and the ChampSim commit. The analysis refuses to mix toolchains.

## 3. Rules, fixed before any results

`python -m evaluator.calibrate --analyze` applies these rules. Its self-test checks them on synthetic data.

| Question | Rule |
|---|---|
| Is a trace admitted? | At the reference length, LRU's demand MPKI (LLC LOAD + RFO misses per 1,000 instructions) is **above 1**, **and** the four policies' IPCs spread by **at least 1% of LRU's IPC**. A trace that ends before the requested instruction count is excluded |
| Which evolution length? | The shortest of L1 and L2 that meets both conditions below, computed over the admitted traces. If neither does, L2, flagged |
| | 1. Its suite geomean speedups rank SRRIP, DRRIP and SHiP in the same order as the reference |
| | 2. Each of those speedups is within **0.5 percentage points** of its reference value |
| Issue 11 (12,000-cycle steps) | Per trace and length, the greatest common divisor of the cycle differences between the four policies, and whether DRRIP's cycle count equals LRU's. If most traces show a common step over 1,000 cycles at the reference length, one time-boxed follow-up job looks for the cause. Otherwise the step is a property of the smoke trace, and the issue closes |

**Outputs:** `calibrate --analyze --write` writes two manifests, which are immutable once written. Their LRU baselines then run as one more array (`TARGETS=baseline`):
- `crc2-evolve-v1`: the admitted traces at the chosen length
- `crc2-validate-v1`: the same traces at 50M + 200M

## 4. Results (2026-10-25)

**The runs:** three arrays on HPC3's CPU nodes, 228 runs in total.
- **Every run `completed`**, and every record validates.
- **One toolchain throughout:** gcc 11.5, ChampSim `410cee6`, project commit `205386c` (clean).
- **Nodes:** tasks landed on `c1`–`c20` and `homacs1`–`4`. ChampSim builds without `-march`, so its binaries are portable.

| Array | Job | Wall time | Slowest run |
|---|---|---|---|
| L1 | 95102 | 15 min | `mcf_46B`, 860 s (predicted about 780 s) |
| L2 | 95199 | 62 min | `mcf_46B`, 62 min (predicted 46 min) |
| ref | 95240 | 3 h 53 min | `mcf_46B`, about 3.7 h |

### Admission: 14 of 19 traces

Speedups are each policy's IPC over LRU's, at 50M + 200M.

| Trace | LRU IPC | LRU demand MPKI | LRU hit rate | SRRIP | DRRIP | SHiP | Spread | Admitted |
|---|---|---|---|---|---|---|---|---|
| GemsFDTD_109B | 0.2873 | 37.60 | 0.019 | -0.90% | -0.77% | -1.07% | 1.07% | yes |
| astar_163B | 0.9088 | 1.36 | 0.316 | -2.08% | +2.19% | +2.12% | 4.27% | yes |
| bwaves_1861B | 0.5954 | 22.85 | 0.000 | -0.11% | +0.21% | +0.45% | 0.56% | no: spread |
| bzip2_183B | 1.3457 | 1.86 | 0.659 | -3.49% | +0.43% | +1.75% | 5.24% | yes |
| cactusADM_734B | 1.0347 | 8.80 | 0.002 | +11.86% | +8.75% | +1.01% | 11.86% | yes |
| calculix_2670B | 3.1739 | 0.01 | 0.000 | +0.00% | +0.00% | +0.00% | 0.00% | no: MPKI |
| gcc_13B | 0.2721 | 20.33 | 0.037 | +7.01% | +6.45% | +8.14% | 8.14% | yes |
| lbm_94B | 0.5920 | 29.59 | 0.000 | +0.07% | -0.36% | -0.39% | 0.46% | no: spread |
| leslie3d_1116B | 0.4311 | 26.86 | 0.084 | -1.25% | -0.23% | -0.22% | 1.25% | yes |
| libquantum_1210B | 0.2621 | 28.70 | 0.000 | +9.91% | -0.23% | -0.38% | 10.29% | yes |
| mcf_46B | 0.1119 | 71.57 | 0.163 | +26.33% | +8.07% | +11.79% | 26.33% | yes |
| milc_360B | 0.4459 | 24.44 | 0.000 | +1.73% | -0.13% | +1.35% | 1.86% | yes |
| omnetpp_340B | 0.3303 | 17.15 | 0.210 | -5.59% | +0.88% | +1.92% | 7.51% | yes |
| soplex_66B | 0.2816 | 26.90 | 0.225 | -0.28% | +11.85% | +11.80% | 12.13% | yes |
| sphinx3_2520B | 0.5521 | 10.49 | 0.186 | +47.74% | +56.28% | +63.12% | 63.12% | yes |
| tonto_2834B | 1.6779 | 0.20 | 0.517 | +0.03% | -0.01% | +0.04% | 0.05% | no: MPKI |
| wrf_1212B | 1.2827 | 1.49 | 0.001 | -0.01% | +0.01% | -0.06% | 0.07% | no: spread |
| xalancbmk_748B | 1.1717 | 2.72 | 0.149 | -2.44% | -0.16% | -1.30% | 2.44% | yes |
| zeusmp_600B | 1.4165 | 2.62 | 0.213 | -4.88% | -2.15% | -3.18% | 4.88% | yes |

**Why the 5 were excluded:**
- **calculix and tonto fit in the cache:** demand MPKI of 0.01 and 0.20.
- **bwaves, lbm and wrf stream:** no policy moves them by 1%.

**The admitted 14 rank the built-ins as the literature does:** SHiP > DRRIP > SRRIP > LRU, with suite geomeans of +5.95%, +5.73% and +5.15%.

**Found later (2026-11-16, `docs/status.md` issue 19):**
- **SRRIP here never sees a fill.** ChampSim's built-in SRRIP at 410cee6 defines no `replacement_cache_fill`, so every new line keeps the distant RRPV its victim had. These SRRIP numbers measure SRRIP with distant insertion, not SRRIP as published.
- **Two admissions depend on it.** `leslie3d_1116B` and `libquantum_1210B` pass the 1% spread rule only because of that SRRIP; without it, their spreads are 0.23% and 0.38%. Both are still traces a policy can move: the fixed Mockingjay gains +4.3% and +9.8% on them at L2. The admitted set stands.
- **DRRIP and SHiP are the corrected versions.** The pinned commit already includes upstream PR #689 (DRRIP set dueling) and #698 (SHiP's tag check), checked 2026-12-08.

### Evolution length: L2, flagged

| Length | SRRIP | DRRIP | SHiP | Same order as ref | Worst error | Best policy agrees | One candidate, 14 traces |
|---|---|---|---|---|---|---|---|
| L1 (10M + 10M) | +7.64% | +5.65% | +5.31% | no | 2.49 pp | 5/14 | 1.2 CPU-h; 14 min on 14 CPUs |
| L2 (20M + 50M) | +3.64% | +4.32% | +5.23% | yes | 1.51 pp | 7/14 | 5.1 CPU-h; 62 min |
| ref (50M + 200M) | +5.15% | +5.73% | +5.95% | reference | | | 19.2 CPU-h; 3.7 h |

Neither short length met the 0.5 pp rule, so the rule's fallback applies: L2, flagged. Accepted on 2026-10-25 over testing a 50M + 100M length first (about 45 CPU-hours more).

**How L2 compares with the reference:**
- **What it gets right:** it ranks the three policies correctly.
- **Where it falls short:** it underestimates every suite speedup, by 0.7–1.5 pp.
- **Per trace, its agreement with the reference is moderate:** across the 42 (policy, trace) speedups, Pearson correlation is 0.97 (dominated by sphinx3's large values) and Spearman rank correlation is 0.75.
- **The largest disagreements:**
  - SRRIP on sphinx3: +32.4% at L2, +47.7% at the reference.
  - SRRIP on zeusmp: +2.4% at L2, −4.9% at the reference.
  - DRRIP on gcc: −0.5% at L2, +6.4% at the reference.

**Part of the gap is the program phase, not just the length.** L2 measures instructions 20M–70M of each SimPoint, while the reference measures 50M–250M.

**What this means for M4/M5:**
- L2 is a screening score, as in ArchAgent (short runs for feedback, validation at 1B).
- Candidates that look best at L2 must be re-scored on `crc2-validate-v1` before any claim.
- Expect some candidates that are good at the reference length to be under-scored during evolution.

**What the baseline campaign showed (2026-11-22).** Ranking the built-ins, which differ by several percent, is easier than ranking Mockingjay's variants, which differ by about 0.1%.
- `crc2-evolve-mj1`'s five best behaviors scored +0.151–0.160% over Mockingjay at L2 and 0.037–0.049% below it at the reference length (job 164531, `docs/status.md`).
- Two broader behaviors, run later, also scored below it there (job 185505). All seven gain only in the first 50M simulated instructions (`docs/score-noise.md`, result 7).
- So at that level, L2's error is larger than the gains it is asked to rank. Longer or differently split lengths are in `docs/future-work.md` (E1, E2), and §5 measures the split.

### Warmup cost

ChampSim 410cee6 warms up without timing:
- Cache and DRAM latencies are zero, register dependencies are dropped, and a mispredict doesn't stall fetch (`src/cache.cc:385`, `src/dram_controller.cc:111`, `src/ooo_cpu.cc:156`, `174`).
- Caches, predictors and replacement state are still trained.
- Both phases read one continuous trace stream, and the boundary resets only statistics.

So warmup costs far less per instruction than simulation on memory-bound traces.

§5 repeats this measurement on the same instructions in the same job, and replaces the table below.

**Measured from the LRU runs' logs** (`raw/<trace>.log`, the cumulative "Simulation time" at the end of each phase):
- Warmup cost is per instruction over the reference runs' 50M-instruction warmups.
- Simulation cost is over the L2 runs' 50M simulated instructions.
- The two come from different runs, and so from different nodes, which vary by up to 1.6× in speed.

| Trace | Warmup, µs per instruction | Simulation, µs per instruction | Ratio |
|---|---|---|---|
| GemsFDTD_109B | 7.5 | 26.5 | 3.5 |
| astar_163B | 6.5 | 8.3 | 1.3 |
| bzip2_183B | 7.9 | 5.6 | 0.7 |
| cactusADM_734B | 11.3 | 9.6 | 0.8 |
| gcc_13B | 8.6 | 31.3 | 3.6 |
| leslie3d_1116B | 8.8 | 28.3 | 3.2 |
| libquantum_1210B | 4.5 | 40.1 | 8.8 |
| mcf_46B | 9.4 | 70.1 | 7.4 |
| milc_360B | 8.4 | 29.5 | 3.5 |
| omnetpp_340B | 7.8 | 25.6 | 3.3 |
| soplex_66B | 4.0 | 27.3 | 6.7 |
| sphinx3_2520B | 3.3 | 11.5 | 3.4 |
| xalancbmk_748B | 5.4 | 6.7 | 1.2 |
| zeusmp_600B | 3.9 | 6.9 | 1.8 |

**Per LRU candidate on the 14 traces:**
- **Today, 20M + 50M:** 5.1 CPU-hours, of which warmup is 0.6.
- **50M + 20M:** about 3.2 CPU-hours (−38%), with mcf's run falling from 62 to about 31 minutes.
- **50M + 50M:** about 5.9 CPU-hours (+15%).

These are estimates for planning, not a new length: a new length needs its own manifest, baselines and ranking check (`docs/future-work.md`, E2).

### Issue 11: closed

- **Admitted traces:** the GCD of the cycle differences between policies is 1 on all 14 at the reference length, and at most 15 at L1 and L2. Cycle counts resolve to single cycles, and DRRIP differs from LRU on every trace except calculix, where all four policies tie.
- **The 12,000-cycle quantum appears only on near-flat traces.** On `tonto_2834B` at the reference length, the differences from LRU are −36,000 (SRRIP), +12,000 (DRRIP) and −48,000 (SHiP). That's the same quantum as on the smoke trace, and both traces are excluded.
- **Rule outcome:** only 1 of 19 traces shows a step over 1,000 cycles at the reference length, so issue 11 closes without the follow-up job. Its cause is still unknown. It's worth revisiting only if evolved policies make near-flat traces matter.

### Outputs

**Two manifests:**
- `configs/experiments/crc2-evolve-v1.json`: the 14 admitted traces at 20M + 50M, with `run_timeout_s` 7,200.
- `configs/experiments/crc2-validate-v1.json`: the same 14 traces at 50M + 200M, with `run_timeout_s` 25,200.

**The analysis** is in `$AFAR_RESULTS/calibration/crc2-v1-analysis.json`.

**A development manifest (M4):** `crc2-dev-v1` holds 4 admitted traces at 10M + 10M: sphinx3, cactusADM, soplex and omnetpp. `python -m evaluator.calibrate --dev` writes it. These traces were picked because:
- they have the largest L1 spreads between the built-ins: 58%, 16%, 21% and 8%
- SHiP, SRRIP and DRRIP are each best on at least one of them
- every run takes at most 6 min, so a candidate takes about 6 min on 4 CPUs

It's for testing the evolution pipeline, not for claims. `--check-baselines` covers its baselines too.

**Later manifests, written by hand from the same pinned traces:**

| Manifest | Traces and length | Use |
|---|---|---|
| `crc2-long3-v1` (2026-11-13) | bzip2, sphinx3 and xalancbmk at 50M + 200M | the false-merge check of behavioral diversity (job 113482, `docs/campaigns.md` §9) |
| `crc2-final-v1` (2026-11-19) | all 19 traces at 200M + 1B, CRC-2's length | final numbers beside ArchAgent's. The reference policies ran on it (job 158331): Mockingjay +12.02% over LRU, against ArchAgent's +11.4%. Its LRU baselines are still the old compiler's (`docs/status.md` issue 20) |

**Baselines:** the LRU baselines of both manifests ran as arrays (`TARGETS=baseline`) at commit `fa9b49c`:

| Manifest | Job | Wall time | Result |
|---|---|---|---|
| `crc2-evolve-v1` | 95426 | 53 min | 14/14 reproduce the L2 calibration's LRU cycles exactly |
| `crc2-validate-v1` | 95440 | 4 h 12 min | 14/14 reproduce the reference calibration's LRU cycles exactly |

`python -m evaluator.calibrate --check-baselines` compared each baseline with its calibration twin, the same simulation run independently.
- **27 of the 28 pairs ran on different nodes,** 17 nodes in all, including `homacs`. So results don't depend on the node, and candidates can be scored on any CPU node against these baselines.
- **Run time does depend on the node.** mcf's 50M + 200M run took 15,043 s on `c1`, against 13,112 s on `c17`, with identical cycles. Across the calibration's four mcf runs the range was 2.6–4.2 h, so `--time` and `run_timeout_s` keep their margins.

## 5. Window and warmup study (2026-12-10)

*From existing logs; no new simulation.*

**The question.** The baseline campaign's gain didn't hold at 50M + 200M (§4, "What the baseline campaign showed"). Could a different split between warmup and simulation give a more accurate score for the same cost or less? In particular, is a much longer warmup, which costs less per instruction, a better buy than more simulated instructions?

**The data:**
- **Runs:** the L1, L2 and reference calibrations, `crc2-final-v1`'s reference policies at 200M + 1B (job 158331), the LRU baselines, and Mockingjay at 20M + 50M (the mj1 seed), 50M + 200M (job 164531) and 200M + 1B.
- **Policies:** LRU, SRRIP, DRRIP, SHiP and Mockingjay on the 14 admitted traces. Mockingjay has no 10M + 10M run.
- **Heartbeats:** every log prints the instructions retired, the cycles and the wall time every 10M instructions. So any 10M-aligned stretch of a run's simulated phase can be scored from them.
- **Scripts:** `warmup_logs.py`, `warmup_cost.py`, `warmup_bias.py`, `warmup_frontier.py` and `warmup_sampled.py`, run from the session's scratch space. They aren't in the repo yet.

**Three facts the analysis rests on:**
1. **A shorter run is the prefix of a longer one with the same warmup.**
   - **One stream:** both phases share each trace's single reader (`src/main.cc:114-121`, `champsim::main` in `src/champsim.cc`).
   - **Statistics reset, state carries over:** the boundary resets only statistics (`O3_CPU::begin_phase`, `CACHE::begin_phase` at `src/cache.cc:841`). The replacement state is initialized once, before warmup.
   - **The logs agree.** LRU's bzip2 log at 20M + 50M shows warmup ending at 20,000,003 instructions and 7,498,504 cycles. Its 50,000,002 simulated instructions take 36,212,047 cycles, exactly the 70M heartbeat's cycles minus warmup's.
   - **So:** 50M + 20M is the first 20M simulated instructions of 50M + 200M, and 200M + 50M of 200M + 1B. Each run's last heartbeat matches its recorded IPC on all 14 traces.
   - **Still to confirm:** this rests on the code and the logs. One real 50M + 20M run would confirm it.
2. **Each trace holds exactly 1,000,000,000 instructions.** The xz index gives 64,000,000,000 bytes of 64-byte records. So the 200M + 1B run simulates trace instructions 200M–1B, wraps (the log says "Reached end of trace" just before 1B), and then simulates 0–200M again. It covers the whole trace once, which makes it the reference here.
3. **The wrap lets the same instructions be compared after different histories.** For example, trace instructions 20M–70M are simulated after 20M of warmup in an L2 run, and after about 1B instructions in the final run.
   - **What "history" means here:** each ChampSim process runs one trace on one core (`evaluator/champsim_build.py`, `run`). So a measurement's history is the earlier part of the same trace in that process, and how it was run (untimed warmup or timed simulation). Nothing carries over from one trace to another, and the order in which a run's traces are evaluated doesn't matter.

### Warmup costs about a third as much as simulation

These are wall times per million instructions, on the same instructions in the same job. The final runs' warmup over trace instructions 0–200M is set against their second pass over the same 200M. Each figure is the median over the five policies.

| Trace | Warmup, s per M instructions | Simulation, s per M instructions | Warmup is cheaper by |
|---|---|---|---|
| libquantum_1210B | 3.4 | 30.5 | 9.0× |
| mcf_46B | 8.5 | 50.3 | 5.9× |
| soplex_66B | 5.3 | 24.3 | 4.6× |
| gcc_13B | 6.1 | 23.7 | 3.9× |
| milc_360B | 6.5 | 24.7 | 3.8× |
| GemsFDTD_109B | 10.0 | 36.7 | 3.7× |
| omnetpp_340B | 7.0 | 19.8 | 2.8× |
| leslie3d_1116B | 8.7 | 23.6 | 2.7× |
| sphinx3_2520B | 4.3 | 9.5 | 2.2× |
| zeusmp_600B | 5.2 | 8.0 | 1.5× |
| astar_163B | 5.5 | 8.0 | 1.5× |
| cactusADM_734B | 9.2 | 12.0 | 1.3× |
| bzip2_183B | 6.1 | 7.7 | 1.3× |
| xalancbmk_748B | 6.6 | 8.0 | 1.2× |
| **All 14** | **92** | **287** | **3.1×** |

- **Adding 10M instructions on every trace** costs about 0.26 CPU-hours as warmup, against 0.77 CPU-hours as simulation (at the 1B runs' average rate).
- **The saving is uneven.** Warmup saves most on memory-bound traces and little on the five where little time goes to memory.
- **This agrees with §4's "Warmup cost" table,** which used different runs and nodes, and replaces it.

### The same instructions give different results after different histories

Here the same trace instructions are compared after a short warmup and after about 1B instructions of history, the final run's second pass:

| Trace instructions, short run | IPC, all five policies: mean and largest difference | Per-trace speedup over LRU: mean and largest difference | 14-trace speedup, short against long history |
|---|---|---|---|
| 10M–20M after 10M of warmup (L1) | 7.6%, 35.6% | 2.4%, 25.8% | SRRIP −0.70%, DRRIP −0.09%, SHiP −0.43% |
| 20M–70M after 20M (L2) | 4.9%, 20.5% | 1.7%, 16.5% | SRRIP −1.22%, DRRIP 0.00%, SHiP −0.37%, Mockingjay −2.86% |
| 50M–200M after 50M (reference) | 3.8%, 13.8% | 1.4%, 9.5% | SRRIP −0.92%, DRRIP −0.47%, SHiP −0.30%, Mockingjay −2.57% |

**Two short runs disagree with each other too.** These comparisons are LRU's IPC on the same instructions:
- **Trace 50M–70M:** the L2 run (20M of warmup, then 30M simulated) against the reference run (50M of warmup). The two differ by 11.8% on GemsFDTD and 8.0% on leslie3d.
- **Trace 200M–250M:** deep in the reference run, against the first 50M of the final run. The two differ by 15.7% on leslie3d and 8.5% on milc.

**On these traces, the differences outlast what a cache holds.**
- **The cache would forget quickly:** on GemsFDTD, leslie3d and milc, LRU's LLC misses replace the whole 2 MB LLC every 1–2M instructions.
- **The differences don't fade:** GemsFDTD's stays at about 14% across 50M–190M.

**The suspected cause, page placement, is ruled out for the large cases** (the layout study, `docs/layout-study.md`, 2026-12-11).
- **Why placement was suspected:**
  - **ChampSim places pages by timing.** It gives each new virtual page the next physical page from a free list, shuffled once with a fixed seed (`randomization: 1` in `configs/champsim/baseline.json`; `src/vmem.cc:48-73` and `107-113`). So where a page lands depends on the order in which pages are first translated, and warmup's timing changes that order.
  - **Placement lasts the whole run.** It decides which LLC set each line maps to (the LLC is physically indexed), and which DRAM bank and row it uses.
- **The test:** the five policies at 20M + 50M under placement seeds 1–4. A new seed moves almost every page, while a different warmup only reorders nearby first touches.
- **The result:** the complete change barely moves the LRU IPCs that history moves most. Over the same trace 50M–70M:

  | Trace | History | Layout (spread over four seeds) |
  |---|---|---|
  | GemsFDTD | 11.75% | 0.22% |
  | leslie3d | 8.01% | 0.51% |
  | milc | 2.85% | 0.14% |

  Only sphinx3 fits placement, with history 3.05% and layout 3.49%.
- **So something else that warmup leaves behind carries over.** Warmup here is a fast mode: no register dependencies, zero cache and pipeline latencies, and DRAM reads answered at once with writes discarded (`src/ooo_cpu.cc:175`, `src/cache.cc:385`, `src/dram_controller.cc:111`). What persists from it for over 100M instructions is unknown.
- **History mostly cancels in speedup:** 0.32% on average over traces and policies, against 0.71% for layout. Layout is the larger noise in the number candidates are ranked by. On Mockingjay it moves the 14-trace speedup between 11.11% and 12.13%, and cactusADM's between +7.1% and +13.4%.
- **Still open:** policies change timing too, so under one seed, pages first touched during the simulated phase may be placed a little differently for different candidates. How much that moves scores is untested.

### Accuracy against the whole trace, by cost

**The reference:** the 14-trace speedups over LRU at 200M + 1B are SRRIP 1.0309, DRRIP 1.0509, SHiP 1.0572 and Mockingjay 1.1464. Each option below is a prefix of a real run, scored the same way.

**The columns:**
- **CPU-hours:** per candidate on 14 traces, at the final runs' rates.
- **Mean and largest error:** the error of each policy's 14-trace speedup against the reference, averaged over the four policies, and the largest of the four.
- **Pairs in order:** of the six pairs of policies, how many keep the reference's order.
- **Per-trace error:** the mean, over policies and traces, of each per-trace speedup's error.

| Warmup + simulation | CPU-hours | Mean error | Largest error | Pairs in order | Per-trace error |
|---|---|---|---|---|---|
| 10M + 10M | 1.0 | 1.78% | 4.41% | 0 of 3 | 4.07% |
| 20M + 10M | 1.3 | 1.56% | 3.48% | 6 of 6 | 5.21% |
| **20M + 50M (search)** | **4.3** | **1.06%** | **2.53%** | **6 of 6** | **3.66%** |
| 50M + 10M | 2.1 | 1.56% | 4.37% | 6 of 6 | 4.69% |
| 50M + 20M | 2.8 | 1.00% | 2.69% | 6 of 6 | 4.50% |
| 50M + 50M | 5.1 | 0.58% | 1.29% | 6 of 6 | 3.72% |
| 50M + 100M | 9.0 | 0.82% | 2.02% | 6 of 6 | 3.08% |
| **50M + 200M (validation)** | **16.6** | **0.82%** | **2.00%** | **6 of 6** | **2.68%** |
| 200M + 10M | 5.9 | 0.97% | 3.16% | 4 of 6 | 4.32% |
| 200M + 50M | 9.0 | 0.90% | 2.89% | 4 of 6 | 3.32% |
| 200M + 100M | 12.8 | 0.75% | 2.14% | 3 of 6 | 2.58% |
| 200M + 200M | 20.5 | 0.47% | 0.68% | 6 of 6 | 1.67% |
| 200M, then 10 windows of 10M spread over the trace | 33.6 | 0.45% | 1.14% | 6 of 6 | 0.95% |

**What it shows:**
- **A longer warmup doesn't buy accuracy by itself.** At about equal cost, more simulation matched or beat more warmup:

  | About | More simulation | More warmup |
  |---|---|---|
  | 5–6 CPU-hours | 50M + 50M: 0.58% mean error, 6 of 6 pairs | 200M + 10M: 0.97%, 4 of 6 |
  | 9 CPU-hours | 50M + 100M: 0.82%, 6 of 6 | 200M + 50M: 0.90%, 4 of 6 |
  | 13 CPU-hours | 50M + 150M: 0.89%, 6 of 6 | 200M + 100M: 0.75%, 3 of 6 |

  After 200M of warmup, SRRIP came out 2.1–3.2% high at windows up to 100M, enough to rank it above DRRIP or SHiP.
- **Warmup's one consistent effect is on Mockingjay.**
  - **On the same instructions,** its 14-trace speedup is 2.6–2.9% lower after 20M or 50M of warmup than after about 1B of history. The built-ins move by −1.2% to 0.0%.
  - **Against the whole trace,** it's 2.5–3.5% low at 20M + 10M to 20M + 50M, and within 0.9% at every 200M length.
  - **Across families,** then, short warmups understate a policy that learns more than they understate the built-ins.
  - **Among Mockingjay variants that learn alike,** the bias mostly cancels.
- **No affordable option is accurate at the level a campaign ranks.**
  - At 16.6 CPU-hours or less, every option is off by 1.3–4.4% on its worst policy, and by 2.7–5.2% per trace on average. A campaign ranks gains of about 0.1%.
  - Even the validation length, 50M + 200M, comes out 2.0% high on SRRIP and 0.46% low on Mockingjay.
- **Spreading the window helps more than moving it.**
  - Five 10M windows spread over the trace have a per-trace error of 1.65%, against 3.32% for one 50M window after the same 200M of warmup. Ten give 0.95%, against 2.58% for one 100M window.
  - But reaching them means warming through the whole trace, so they cost 1.7–2× the validation length (28.5 and 33.6 CPU-hours).
  - The spread windows come from inside the reference runs, so this measures sampling error only.
- **Caveats:**
  - **Four policies and LRU only.** mj1's finalists never ran at 200M + 1B, so this can't say whether they or Mockingjay lead on the whole trace.
  - **The 200M rows flatter themselves.** They're prefixes of the reference run, so they share its page placement and history.
  - **Costs vary by node,** by up to 1.6×.

### mj1's finalists by length

**Where these come from:** the 50M + 200M runs' heartbeats give every 50M + N score (fact 1), with LRU from the same runs:

| Policy | 50M + 10M | 50M + 20M | 50M + 50M | 50M + 100M | 50M + 150M | 50M + 200M |
|---|---|---|---|---|---|---|
| SRRIP | 1.0245 | 1.0308 | 1.0397 | 1.0517 | 1.0494 | 1.0515 |
| DRRIP | 1.0380 | 1.0396 | 1.0511 | 1.0546 | 1.0586 | 1.0573 |
| SHiP | 1.0567 | 1.0594 | 1.0589 | 1.0590 | 1.0609 | 1.0595 |
| Mockingjay | 1.0963 | 1.1156 | 1.1316 | 1.1378 | 1.1386 | 1.1412 |
| mj1's five finalists | 1.0992–1.0999 | 1.1169–1.1175 | 1.1327–1.1330 | 1.1380–1.1382 | 1.1384–1.1387 | 1.1406–1.1408 |

- **At 50M + 20M the finalists beat Mockingjay by about 0.15%,** the same wrong answer as the search length, 20M + 50M. Their edge shrinks as the window grows:
  - about +0.10% at 50M
  - +0.01–0.04% at 100M
  - about zero at 150M
  - negative only at 200M
- **cactusADM's gain sits in one stretch of the trace,** roughly instructions 30M–110M. Measured against Mockingjay by 10M segment:
  - **In the 50M + 200M run:** g15's gain was +1.2% to +3.7% over the first 60M simulated instructions (trace 50M–110M), then about 0.
  - **In the 20M + 50M runs:** it grew over trace 30M–60M (+0.8%, +2.4%, +3.6%, +6.9%).

### What this changes

- **The split between warmup and simulation is settled for now.** Neither 50M + 20M nor a longer warmup is a cheap route to accuracy (`docs/future-work.md`, E2).
- **Placement sensitivity was measured first** (`docs/layout-study.md`). It is a noise floor that longer windows reduce only slowly. For Mockingjay-like policies it is larger than mj1's gain, so any length that gets tuned needs several placement seeds too (`docs/future-work.md`, E3).
