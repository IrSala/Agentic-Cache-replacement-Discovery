# AFAR_HPC

A reproducible OpenEvolve + ChampSim environment for SJSU CoE HPC. It is the foundation for evolving ChampSim cache-replacement policies with OpenEvolve, staged across GPU (generation) and CPU (evaluation) Slurm jobs.

**Status (2026-12-09):** milestones M0–M6 of [docs/roadmap.md](docs/roadmap.md) are complete, and the baseline campaign has finished. M7, comparing research levers against that baseline, is next. See [docs/status.md](docs/status.md) for what works and the evidence, and [docs/future-work.md](docs/future-work.md) for ideas not yet planned.
- **Setup:** a fresh clone builds on coe-hpc1 with `make setup` and runs on COE-HPC3 with no modules.
- **Campaigns:** evolution runs as staged campaigns that last days, unattended ([docs/campaigns.md](docs/campaigns.md)). A short GPU job serves an LLM with vLLM and writes a generation of candidates, CPU arrays evaluate them, and a watchdog recovers failures. Every campaign is a run spec assembled from named parts: seed, model, prompt, search settings and evaluator ([docs/run-specs.md](docs/run-specs.md)).
- **Scoring:** the evaluator builds each candidate into ChampSim, simulates the manifest's traces and scores IPC against LRU ([docs/experiment-contract.md](docs/experiment-contract.md)).
- **Traces:** M3 calibrated the 19 CRC-2 traces ArchAgent used. 14 separate the policies, giving `crc2-evolve-v1` (20M + 50M, the search score) and `crc2-validate-v1` (50M + 200M); `crc2-final-v1` runs all 19 at CRC-2's 200M + 1B ([docs/trace-calibration.md](docs/trace-calibration.md)).
- **The baseline, `crc2-evolve-mj1`:** it starts from a checked port of Mockingjay (`seeds/mockingjay.h`, `ports/mockingjay/`), with Qwen3.6-27B, under CRC-2's rules. It ran 25 generations for 2,673 CPU-hours. Its best was +0.16% over the seed at the search length, which didn't hold at 50M + 200M. Our Mockingjay scores +12.02% over LRU at CRC-2's length, beside ArchAgent's +11.4%.
- **Measurement:** tools report a campaign's cost, its distinct behaviors, and each LLM reply as valid, novel or improving. Research levers are documented one per page in [docs/levers/](docs/levers/README.md).

## Two clusters, one workflow

New to the SJSU HPC? Start with [docs/sjsu-hpc-workflow.md](docs/sjsu-hpc-workflow.md): what an HPC is, how SJSU's is configured, and how to develop on it.

SJSU CoE HPC is two clusters that share storage:

| | coe-hpc1 (login node) | COE-HPC3 (g17 + compute/GPU nodes) |
|---|---|---|
| OS | CentOS 7, glibc 2.17 | Rocky Linux 9, glibc 2.34 |
| Internet | yes | no |
| Module tree (`/opt/ohpc/pub`) | its own (local disk) | its own (different) |
| `/home`, `/data`, `/scratch` | shared | shared |
| Used for | editing, building, small tests | `sbatch`, `squeue`, `sacct`; all jobs |

| Step | Where |
|---|---|
| Edit, `make setup`, small tests (`make check`, `make smoke`, `make oe-*`) | coe-hpc1 |
| Submit and monitor jobs | g17 (`ssh coe-hpc3` from coe-hpc1) |
| Jobs run | COE-HPC3 nodes |
| Read logs | anywhere: `logs/` is on the shared `/home` |

### Portability rules

These rules are why a build made on coe-hpc1 runs in HPC3 jobs:
1. **Everything a job uses lives on shared storage** (`/home`, `/data`, `/scratch`), at the same path on both clusters.
2. **It's built on coe-hpc1.** Its glibc 2.17 is the floor, so binaries also run on HPC3's newer glibc:
   - Python is a portable CPython build ([python-build-standalone](https://github.com/astral-sh/python-build-standalone), glibc ≥ 2.17) in `.python/`, and both venvs are made from it.
   - ChampSim is linked with `-static-libstdc++ -static-libgcc`, so it needs only glibc.
3. **Nothing that runs in a job loads coe-hpc1 modules.** Modules (`env/modules.sh`) exist only on coe-hpc1 and are used only for *building*. Jobs source `env/site.sh`, which sets paths and loads no modules. Lmod collections (`module save`/`restore`) are per-cluster for the same reason.
4. **Every environment change is checked on HPC3** with `slurm/check.sbatch` before real work.

## What is pinned

| Component | Version | Pinned in |
|---|---|---|
| Python | CPython 3.11.16, python-build-standalone `20260924` (sha256-verified) | `env/python.pin` |
| OpenEvolve | 0.4.0 (PyPI) | `env/controller-requirements.in` → `.txt` lock |
| ChampSim | `410cee6` (upstream) | git submodule `external/ChampSim` |
| vcpkg (ChampSim's C++ deps) | `6d7bf7e` | ChampSim's own submodule |
| Build compiler | Spack GCC 12.2.0 (coe-hpc1 module; libstdc++ linked statically) | `env/modules.sh` |
| Candidate compiler | each HPC3 CPU node's system `g++` 11.5, checked against the baselines' (`docs/status.md` issue 20; Red Hat 11.5.0-17 on most c-nodes since 2026-11-20) | the evaluator's compiler check (contract §4) |
| ChampSim config | upstream default (1 core, no prefetch, LLC LRU) | `configs/champsim/baseline.json` |

`env/versions.txt` and `env/modules.lock.txt` record the environment the last time it was verified.

## Quickstart

**On coe-hpc1** (it has internet; g17 doesn't), clone onto shared storage. Anywhere under `/home` or `/data` works:

```bash
git clone --recurse-submodules <repo-url> AFAR_HPC
```

```bash
cd AFAR_HPC && make setup
```

`make setup` runs these steps in order and stops at the first failure:
1. fetch the submodules
2. download the pinned Python into `.python/`
3. create `.venv/controller` and `.venv/evaluator` from the lock files
4. install ChampSim's C++ dependencies with vcpkg
5. build `build/baseline/champsim`
6. run `make check`

It needs no Slurm allocation; builds run on the login node with `-j2`. A fresh clone took 392 s with pip's and vcpkg's caches turned off, as for a new account (2026-10-21), and less with vcpkg's binary cache (`~/.cache/vcpkg`) populated.

**On g17**, confirm that HPC3 sees a working environment:

```bash
ssh coe-hpc3
```

```bash
cd ~/AFAR_HPC && env/check.sh --runtime && sbatch slurm/check.sbatch
```

To work interactively on either cluster (site paths plus the OpenEvolve venv, no modules):

```bash
source env/activate.sh
```

An optional seconds-long ChampSim sanity run (traces are not in the repo):

```bash
make smoke TRACE=/path/to/602.gcc_s-1850B.champsimtrace.xz
```

Anything longer than `make smoke` belongs in a Slurm job, not on a login node.

### LLM assets (once per group)

The model and the vLLM container (about 21 GB) live in `$AFAR_ASSETS`, not in the clone. Fetch them on coe-hpc1:

```bash
make llm-fetch
```

Then pack the container on HPC3, from g17:

```bash
sbatch slurm/build_sif.sbatch
```

- `make llm-fetch` skips whatever is already there.
- If a group member already has these files, point `AFAR_ASSETS` at their copy and skip both steps (see Environment rules).
- `docs/llm-serving.md` explains the two-step container build.

### GPU jobs (from g17)

Every OpenEvolve run is a **run spec**, `configs/runs/<name>.yaml`. It names the seed, model, prompt, search settings and evaluator policy, all swappable by name; [docs/run-specs.md](docs/run-specs.md) explains the parts. Check a spec on coe-hpc1, then submit it on g17. Check each request with `--test-only` first. Exclude `cs002` until its faulty GPU 0 is repaired.

```bash
make oe-check SPEC=champsim-compile-v1
```

```bash
sbatch --test-only --exclude=cs002 --export=ALL,SPEC=champsim-compile-v1 slurm/openevolve.sbatch
```

```bash
sbatch --exclude=cs002 --export=ALL,SPEC=champsim-compile-v1 slurm/openevolve.sbatch
```

| Job script | What it runs | Output |
|---|---|---|
| `slurm/openevolve.sbatch` | any run spec: `SPEC=toy-v1` (R6), `SPEC=champsim-compile-v1` (R7) | `runs/<spec>-<id>/`, with `run.json` and `evaluations.jsonl` |
| `slurm/llm_ping.sbatch` | the vLLM server, checked through OpenEvolve's client | `logs/llm-ping-<id>.out` |
| `slurm/llm_replay.sbatch` | campaigns' recorded prompts, sent to a model profile a generation at a time (`PROFILE=`, `REPLAY=<campaign>:<gens>+…`) | `$AFAR_RESULTS/llm-replay/<profile>-<id>/`; compare with `make llm-replay-check` |

- **Resume** a run in its own directory, from its newest checkpoint, with `--export=ALL,SPEC=<name>,RESUME=runs/<run>`. `CHECKPOINT=<dir>` instead starts a new run from that checkpoint. `ITERATIONS=N` overrides the spec's count.
- **Summarize** a run with `make oe-summary RUN=runs/<run>`, or list its parts with `python -m controller.runspec --describe runs/<run>`.
- **Test without a GPU:** `slurm/openevolve.sbatch`'s header shows how to run it on coe-hpc1 against a stand-in server (`AFAR_LLM_FAKE=1`, or the `fake-v1` model profile).

### Campaigns (from g17)

Real runs are staged campaigns: a run spec with a `campaign:` section ([docs/campaigns.md](docs/campaigns.md)). Check the spec and estimate its cost on coe-hpc1:

```bash
make oe-check SPEC=crc2-evolve-mj1 && make campaign-estimate SPEC=crc2-evolve-mj1
```

Then start it on g17, with your address set so a halt can mail you:

```bash
export AFAR_MAIL_USER=<you>@sjsu.edu
```

```bash
make campaign-start SPEC=<spec> NAME=<campaign id>
```

Follow it from either cluster with `make campaign-status C=<id>`. Afterwards, `campaign-report`, `campaign-diversity` and `campaign-screen` measure its cost, its behaviors and the duplicate screen.

## Make targets (coe-hpc1)

| target | does |
|---|---|
| `setup` | `submodules python venvs vcpkg champsim check` |
| `submodules` | `git submodule update --init --recursive` |
| `python` | download the pinned portable CPython into `.python/` and verify its sha256 |
| `venvs` | create both venvs from `env/*-requirements.txt` using `.python/` |
| `vcpkg` | bootstrap vcpkg and install ChampSim's dependencies (`--clean-after-build`) |
| `champsim` | `config.sh` + `make` (static libstdc++) with `configs/champsim/baseline.json` → `build/baseline/champsim` |
| `check` | build checks (with modules), then run-time checks in a clean, job-like environment |
| `check-runtime` | only the run-time checks, in a clean environment |
| `smoke TRACE=…` | 10K warmup + 10K simulated instructions, JSON output parsed |
| `oe-check SPEC=…` | validate one run spec, or all of `configs/runs/`, with every part it names (the resolver's self-test first; no GPU) |
| `campaign-start SPEC=…` | start a staged campaign (M5) from a run spec with a `campaign:` section; on g17 (`NAME=`, `EXCLUDE=`) |
| `campaign-status C=…` / `campaign-stop C=…` / `campaign-resume C=…` | a campaign's state, generations, heartbeat and use / halt it after the current stage (`NOW=1`: cancel its jobs and halt now) / resubmit its current stage |
| `campaign-report C=…` / `campaign-estimate SPEC=…` | what a campaign's jobs did with their CPUs and GPU, per generation and per trace (`SACCT=1` on g17 adds Slurm's view) / a spec's CPU-hours and time before it runs (`docs/campaigns.md` §8) |
| `campaign-diversity C=…` | how many different behaviors a campaign's candidates showed, judged by their per-trace results, per generation and island (`docs/campaigns.md` §9) |
| `campaign-screen C=… [TRACE=…[,…]] [CPUS=…]` | replay the duplicate screen on a campaign's records: matches, wrong matches and CPU-hours saved for each trace as the screen, and in detail for `TRACE` (one or several) (`docs/levers/evaluation/duplicate-screen.md`) |
| `campaign-selftest` | the staged pipeline end to end on coe-hpc1: fake LLM, local executor, injected faults, the watchdog and stop conditions (~1.5 min) |
| `mail-test` | on g17: test mail delivery to `$AFAR_MAIL_USER`, from a CPU node and from Slurm (M6) |
| `oe-check-config` | load the hand-written `configs/openevolve/*.yaml` with OpenEvolve's loader; fail on unknown keys |
| `oe-toy-manual` | run OpenEvolve's toy example with no LLM (`llm.manual_mode`). Each prompt appears as `$(OUT)/manual_tasks_queue/<id>.json`; answer it by writing `<id>.answer.json` containing `{"answer": "<SEARCH/REPLACE diff>"}`. Options: `OUT=`, `CHECKPOINT=<dir>` to resume, `ITERATIONS=` (counted from the checkpoint) |
| `oe-summary RUN=…` | one row per iteration of an OpenEvolve run: outcome or evaluator status, score, LLM and evaluation seconds, tokens |
| `oe-compile-selftest` | check the compile-only evaluator on variants of the seed, covering every status and the timeout kill (after `make champsim`) |
| `evaluator-selftest` | self-test result records, manifests, static checks, fitness functions, the calibration rules and the analysis tools (seconds) |
| `measure-offline` | rebuild the run-stats table from every stored run, then write the score-noise and robust-rank reports to `$AFAR_RESULTS/analysis/` (about 6 min, reads only; `docs/score-noise.md`) |
| `baseline-local EXP=…` | M1's reference run of the coe-hpc1-built binary for a manifest, writing to `$AFAR_RESULTS/reference/`. Seconds-long manifests only (`smoke-tiny-v1`) |
| `evaluate-selftest` | build and run variants of the seed through the real evaluator, covering every contract status (a few minutes; Spack gcc 12 on coe-hpc1) |
| `llm-fetch` | download a model profile's weights (`PROFILE=`, default `qwen2.5-coder-7b-v1`) and unpack the vLLM container into `$AFAR_ASSETS` (`LLM_PARTS=sandbox` or `model`; needs internet) |
| `llm-replay-check R=…` | compare a replay's replies with its source campaigns' on the same prompts: the funnel from answered to compiles, paired counts, timing and vLLM's queue (coe-hpc1, which has the compiler) |
| `llm-replay-selftest` | the replay and its check against a stand-in model (seconds) |
| `traces-fetch` | download the CRC-2 folder zip (28 GB) to `$AFAR_ASSETS/traces/crc2/`, extract the 19 traces ArchAgent used, pin them in `configs/traces/crc2-archagent19.json` and delete the zip (needs internet) |
| `env-record` | rewrite `env/modules.lock.txt` and `env/versions.txt` |
| `lock` | re-resolve `env/*-requirements.in` into the `.txt` locks (needs internet) |
| `clean` / `distclean` | remove build outputs / also `.python/`, the venvs and `vcpkg_installed/` |

Set `JOBS=N` to change build parallelism (default 2).

## Layout

```
env/
  python.pin                    portable CPython version, release and sha256
  modules.sh                    build-time modules (coe-hpc1 only; sourced by make)
  site.sh                       run-time paths for both clusters (AFAR_ROOT, AFAR_ASSETS); no modules
  activate.sh                   site.sh + controller venv
  controller-requirements.in    OpenEvolve (edit this)
  controller-requirements.txt   pinned lock (generated by `make lock`)
  evaluator-requirements.in     ChampSim-side Python deps (stdlib only for now)
  evaluator-requirements.txt    pinned lock
  check.sh                      --build (coe-hpc1) and --runtime (either cluster) checks
  lock.sh, record-versions.sh
  modules.lock.txt, versions.txt   recorded evidence (generated by `make env-record`)
slurm/                          batch jobs (submit from the repo root on g17)
  baseline.sbatch               LRU baselines for experiment manifests on a CPU node (M1)
  toolchain_test.sbatch         can the node compiler build ChampSim, and what a candidate build costs (M2)
  evaluate.sbatch               evaluate candidates, built-ins or the LRU baseline with the real evaluator (M2)
  calibrate_array.sbatch        a Slurm array: one (target, trace) pair of a manifest per task, on 1 CPU (M3)
  check.sbatch, discover_gpu.sbatch   environment checks on a CPU node / an A100 node
  build_sif.sbatch              pack the vLLM container into a .sif on a cpuqs node
  llm_serve.sh                  sourced by GPU jobs: start, health-check and stop the vLLM sidecar
  llm_ping.sbatch               serve the model and check it through OpenEvolve's client
  llm_replay.sbatch             send campaigns' recorded prompts to a model profile (R8)
  openevolve.sbatch             one OpenEvolve run from a run spec (SPEC=), with resume (M4)
  campaign_generate.sbatch, campaign_evaluate.sbatch, campaign_aggregate.sbatch   a staged campaign's stages, submitted by the campaign itself (M5)
  campaign_handle.sbatch, campaign_heartbeat.sbatch   its watchdog: a stage job's failure handler, and the hourly heartbeat (M6)
  mail_test.sbatch              tests mail delivery from HPC3 (make mail-test)
configs/champsim/baseline.json  ChampSim configuration for baseline builds
configs/runs/                   run specs: one OpenEvolve run configuration each, naming the parts below (docs/run-specs.md)
configs/models/                 model profiles: qwen2.5-coder-7b-v1.env, qwen3.6-27b-fp8-v1.env, qwen3.6-27b-fp8-v2.env (the baseline's), fake-v1.env
configs/prompts/                prompt profiles: a system message and OpenEvolve template overrides per directory
                                (champsim-rewrite-v1; champsim-crc2-v1, CRC-2's rules for a Mockingjay seed; toy-v1)
configs/search/                 search profiles: OpenEvolve database and evolution settings
configs/llm/vllm.env            the pinned vLLM image, shared by all model profiles
configs/openevolve/             OpenEvolve configs: toy.yaml, toy-manual.yaml, champsim-compile.yaml
configs/experiments/            experiment manifests (contract §2): smoke-*, crc2-tiny-v1, crc2-dev-v1, crc2-cal-{L1,L2,ref}-v1,
                                crc2-evolve-v1, crc2-validate-v1, crc2-long3-v1, crc2-final-v1
configs/traces/                 pinned trace sets: crc2-archagent19.json (sha256, size, instructions) and the CRC-2 zip's member list
seeds/evolved_repl.h            the default seed: a header-only port of ChampSim's LRU, whose frame every seed keeps
seeds/mockingjay.h              the baseline campaign's seed: the checked Mockingjay port in the same frame
ports/mockingjay/               Mockingjay as uploaded and as fixed (three bugs); the checks are recorded in docs/status.md
controller/                     the OpenEvolve side: runspec.py (resolve and check run specs), oe_config.py,
                                campaign.py and executor.py (staged campaigns), oe_adapter.py (the only code using OpenEvolve's internals),
                                report.py (cost and best so far), diversity.py (behaviors, the reply funnel, the screen replay),
                                llm_replay.py (recorded prompts against another model)
evaluator/                      candidate evaluation (a Python package; standard library only, except compile_check.py)
  compile_check.py              OpenEvolve evaluator for candidates (compile-only stub)
  manifest.py, results.py       experiment manifests and result records (contract §2, §3)
  run_baseline.py, proc.py      LRU baseline runner; subprocesses killed as a whole group on timeout (or on a cancel event)
  champsim_build.py             build and run ChampSim in a private copy of its source tree
  prebuilt.py                   the prebuilt base tree each candidate build starts from
  static_checks.py, fitness.py  EVOLVE-BLOCK rules and forbidden calls; named, versioned fitness functions
  screen.py                     the duplicate screen's behavior keys and index
  policies/                     evaluator policies: compile_only (R7) and champsim_ipc (real fitness)
  evaluate_candidate.py         command line: one candidate x one manifest -> records + summary.json
  openevolve_adapter.py         OpenEvolve's evaluate() for any registered policy, driven by the run's run.json
  toolchain_test.py             the measurements behind the candidate build strategy
  calibrate.py                  M3: write the calibration manifests, then apply the pre-set admission and length rules
  layout_study.py               E3: page-placement seeds 2-4, their manifests and the study's analysis
  run_stats.py                  M1, M5: every stored run's full ChampSim counters and 10M-segment timeline, in one table
  score_noise.py                per-trace error of the search score from the window, history and placement
  robust_rank.py                E9, S1: a campaign's behaviors re-ranked under fitness versions one trace can't carry
scripts/                        llm_fetch.sh, traces_fetch_crc2.py, llm_ping.py, fake_llm_server.py, oe_check_config.py, oe_run_summary.py
scripts/analysis/               one-off analysis scripts behind numbers in the docs (I3), with a README
examples/function_minimization/ OpenEvolve's own example (v0.4.0), used to test OpenEvolve itself
docs/status.md                  what works, the evidence, open issues and next steps
docs/roadmap.md                 the plan to an autonomous, multi-node research system (M0–M7)
docs/future-work.md             ideas after the baseline campaign, not yet planned: the catalog and the order
docs/future-work-details.md     each of those ideas in full, and the evidence behind them
docs/sjsu-hpc-workflow.md       how to develop on SJSU HPC (for new users and coding agents)
docs/llm-serving.md             LLM serving on HPC3: GPU facts, pinned assets, R5–R6 and R8 results
docs/champsim-evaluator.md      how candidates are checked and compiled, and R7 results
docs/experiment-contract.md     candidate format, manifest, result schema, fitness, failure policy (v0)
docs/trace-calibration.md       M3: the CRC-2 trace suite, the calibration rules and their results
docs/layout-study.md            E3: how far page placement alone moves IPC and speedup, and its results (2026-12-11)
docs/score-noise.md             how far to trust the search score: its errors per trace, robust rankings, and mj1 candidates under other placement seeds
docs/run-specs.md               M4: run specs, the swappable parts, and how to add one
docs/campaigns.md               M5–M6: staged campaigns (GPU generates, CPU arrays evaluate), their state, failure handling, watchdog,
                                limits, cost and behavioral diversity
docs/levers/                    one document per research lever, by pipeline stage, and when a lever gets a run-spec switch
research_notes/                 literature notes behind the metrics and diversity work, with sources
external/ChampSim/              ChampSim submodule
runs/                           OpenEvolve output, one directory per job (ignored by git)
logs/                           Slurm job logs (contents ignored by git)
```

## Environment rules

- **Venvs are disposable and tied to their location.** If you move the clone, run `make distclean setup`.
- **pip installs wheels only** (`--only-binary=:all:`). Building on glibc 2.17 means pip picks wheels that run on both clusters; numpy resolves to 2.2.6.
- **Large assets** (LLM containers, model weights) go to `$AFAR_ASSETS`, which defaults to `/data/cmpe295-bond/$USER/afar`. If you aren't in that group, set `AFAR_ASSETS` before sourcing `env/site.sh`.
- **Sharing assets:** jobs only *read* `$AFAR_ASSETS`. Files there are readable by the whole group by default, so teammates can use one copy: export `AFAR_ASSETS=<that path>`, for example in `~/.bashrc`, before `make` and `sbatch`, and skip `make llm-fetch`.
  - The pinned file names include their versions, so a mismatched copy fails at job start rather than silently.
  - **Known gap:** `make check` currently requires `$AFAR_ASSETS` to be writable (`docs/status.md`, issue 7).
- **Results** (baselines, later campaigns) go to `$AFAR_RESULTS`, which defaults to `/data/cmpe295-bond/$USER/afar/results`. It defaults from `$USER`, so it stays writable when `AFAR_ASSETS` is a teammate's read-only copy.
- **Keep `/home` small:** the Makefile runs pip with `--no-cache-dir`, so setup adds nothing to `~/.cache/pip`.

## Changing a pin

- **Python packages:** edit `env/<role>-requirements.in`, run `make lock venvs check`, and commit both the `.in` and `.txt` files.
- **Python itself:** update all three values in `env/python.pin`, run `make venvs check`, and commit.
- **ChampSim:**
  1. `git -C external/ChampSim checkout <commit>`
  2. `git submodule update --init --recursive`
  3. `make vcpkg champsim check`
  4. commit the submodule change
- **Build modules:** edit `env/modules.sh`, run `make distclean setup env-record`, and commit.

Each of these changes should be followed by `sbatch slurm/check.sbatch` from g17.

## Porting to another cluster

Edit `env/modules.sh` (build tools) and `env/site.sh` (paths). The build host must provide:
- a C++17 compiler that has a static `libstdc++.a` (GCC 12.2 is known good)
- git ≥ 2.7 (required by vcpkg)
- internet access
- glibc no newer than the glibc of the nodes that run the jobs

## Disk usage

Measured after `make setup` (see `env/versions.txt`):

| Item | Size |
|---|---|
| `external/ChampSim/vcpkg` (port metadata + vcpkg's own cmake/ninja) | 316 MB |
| `vcpkg_installed/` | 22 MB |
| `.python/` | 111 MB |
| `.venv/controller` | 151 MB |
| `.venv/evaluator` | 33 MB |
| total for the environment | about 0.65 GB |
| whole fresh clone, including git history and `build/` (2026-10-21) | 795 MB |
| `$AFAR_ASSETS` on `/data`: model 14 GB + container 7.1 GB | about 21 GB, plus 21 GB of unpacked container while the `.sif` is built |
| `$AFAR_ASSETS/traces/crc2/` (`make traces-fetch`) | 5.4 GB, plus the 28 GB folder zip while it's fetched |

`--clean-after-build` already removes vcpkg's source downloads and build trees.

`/home` is a shared NFS volume that is nearly full (99% at last check). Keep trace sets and LLM assets on `/data` or `/scratch` and pass them by path. Traces are about 0.7 GB each and never belong in this repo.
