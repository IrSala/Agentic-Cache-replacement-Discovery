"""Page-layout study (E3): how much IPC and speedup over LRU move when only page placement changes.

    python -m evaluator.layout_study --plan               write the seed configs and manifests, print the array commands
    python -m evaluator.layout_study --analyze [--json P] report from the records (any that exist so far)
    python -m evaluator.layout_study --smoke              seed 2 against seed 1 on a short run of one trace, here (minutes)
    python -m evaluator.layout_study --selftest           (seconds)

ChampSim gives each new virtual page the next physical page from a list it shuffles once
with the configuration's virtual_memory.randomization seed (src/vmem.cc). The LLC is
physically indexed, so the seed decides which cache sets, and which DRAM banks and rows,
each page uses. The stock configuration (configs/champsim/baseline.json) uses seed 1.

This study adds seeds 2, 3 and 4, as copies of the stock configuration that differ in
nothing else (configs/champsim/baseline-placement-seed<n>.json), named by the manifests'
champsim.base_config. It runs LRU, SRRIP, DRRIP, SHiP and Mockingjay (seeds/mockingjay.h,
the mj1 seed) at the search length, 20M + 50M, on crc2-evolve-v1's 14 traces, unscored,
with slurm/calibrate_array.sbatch. Seed 1's runs already exist (crc2-cal-L2-v1 and the mj1
seed's evaluation) and are reused.

--analyze reports, per trace and policy (docs/layout-study.md):
  layout   IPC, and speedup over LRU paired by seed, across the four seeds
  suite    each policy's 14-trace geomean speedup under each seed, and the policies' order
  length   whether the spread shrinks from 10M to 50M simulated instructions (heartbeats)
  history  beside the layout spread on trace instructions 50M-70M, the difference between
           20M of warmup (crc2-cal-L2-v1) and 50M (crc2-cal-ref-v1) on the same instructions
           (docs/trace-calibration.md section 5): does warmup move results as much as layout?
"""

import argparse
import json
import math
import os
import re
import statistics
import sys
import tempfile
from pathlib import Path

from evaluator import champsim_build as cb
from evaluator import manifest as manifest_mod
from evaluator import results

ROOT = cb.ROOT
EXPERIMENTS = ROOT / "configs" / "experiments"
SOURCE = EXPERIMENTS / "crc2-evolve-v1.json"     # the 14 traces at the search length, 20M + 50M
STOCK_SEED, SEEDS = 1, (2, 3, 4)
SEED_FIELD = '"randomization": 1'
MOCKINGJAY = "seeds/mockingjay.h"                # same code as ports/mockingjay/mockingjay-fixed.h
BUILTINS = ("lru", "srrip", "drrip", "ship")
POLICIES = BUILTINS + ("mockingjay",)
CONTENDERS = POLICIES[1:]
TARGETS = " ".join([f"builtin:{p}" for p in BUILTINS] + [MOCKINGJAY])
SLURM_TIME, ARRAY_LIMIT = "02:30:00", 13         # three arrays at once: 39 tasks at most
WARMUP_M, SIM_M = 20, 50
LENGTHS_M = (10, 20, 30, 40, 50)                 # simulated prefixes, from the heartbeats
HISTORY_M = (50, 70)                             # trace instructions in both the 20M + 50M and 50M + 200M runs
# The 50M-warmup runs for the history comparison. Mockingjay's is mockingjay-fixed.h (the
# same code as seeds/mockingjay.h; only comments differ), run as crc2-validate-v1.
HISTORY_DIRS = {**{p: f"calibration/crc2-cal-ref-v1/builtin-{p}" for p in BUILTINS},
                "mockingjay": "calibration/crc2-validate-v1/378e4f2e6345ad14"}
HB = re.compile(r"^(Heartbeat|Warmup finished|Simulation finished|Simulation complete) CPU 0 instructions: (\d+) cycles: (\d+)")


def config_path(seed):
    return cb.BASE_CONFIG if seed == STOCK_SEED else cb.BASE_CONFIG.with_name(f"baseline-placement-seed{seed}.json")


def experiment_id(seed):
    return f"crc2-layout-s{seed}-v1"


def mockingjay_dir():
    """The calibration directory name of seeds/mockingjay.h: its candidate id (evaluate_candidate)."""
    return results.sha256_bytes((ROOT / MOCKINGJAY).read_text().encode())[:16]


def run_dirs(seed):
    """policy -> the run directory under $AFAR_RESULTS for this seed."""
    mj = mockingjay_dir()
    if seed == STOCK_SEED:
        dirs = {p: f"calibration/crc2-cal-L2-v1/builtin-{p}" for p in BUILTINS}
        dirs["mockingjay"] = f"evaluations/crc2-evolve-v1/champsim_ipc/{mj}"
        return dirs
    dirs = {p: f"calibration/{experiment_id(seed)}/builtin-{p}" for p in BUILTINS}
    dirs["mockingjay"] = f"calibration/{experiment_id(seed)}/{mj}"
    return dirs


def results_dir():
    value = os.environ.get("AFAR_RESULTS")
    if not value:
        sys.exit("layout_study: AFAR_RESULTS is not set; source env/site.sh first")
    return Path(value)


# --- planning ---------------------------------------------------------------

def seed_config_text(seed):
    """The stock configuration's text with only the placement seed changed."""
    text = cb.BASE_CONFIG.read_text()
    if text.count(SEED_FIELD) != 1:
        sys.exit(f"layout_study: expected exactly one {SEED_FIELD} in {cb.BASE_CONFIG}")
    return text.replace(SEED_FIELD, f'"randomization": {seed}')


def manifest_data(seed):
    data = json.loads(SOURCE.read_text())
    data["experiment_id"] = experiment_id(seed)
    data["purpose"] = (f"Layout study (E3, docs/layout-study.md): crc2-evolve-v1's 14 traces at 20M + 50M with "
                       f"ChampSim's page-placement seed {seed} instead of 1, and nothing else changed. Run unscored "
                       f"with slurm/calibrate_array.sbatch; not for campaigns.")
    data["champsim"]["base_config"] = str(config_path(seed).relative_to(ROOT))
    return data


def write_once(path, text):
    """Write path; refuse to change an existing file (configs and manifests are immutable once used)."""
    if path.exists() and path.read_text() != text:
        sys.exit(f"layout_study: {path} exists with different content; it's immutable once used, so make a -v2")
    path.write_text(text)
    return path


def seed1_cost(root):
    """CPU-hours per policy and the longest task, from seed 1's runs of the same length."""
    hours, longest, found = {}, 0.0, 0
    traces = [t["id"] for t in json.loads(SOURCE.read_text())["traces"]]
    for policy, rel in run_dirs(STOCK_SEED).items():
        secs = []
        for trace in traces:
            rec = load_record(root / rel, trace)
            if rec:
                secs.append((rec.get("run_seconds") or 0) + (rec.get("build_seconds") or 0))
        found += len(secs)
        hours[policy] = sum(secs) / 3600
        longest = max([longest] + secs)
    return hours, longest, found


def plan():
    for seed in SEEDS:
        path = write_once(config_path(seed), seed_config_text(seed))
        print(f"wrote {path.relative_to(ROOT)}")
        data = manifest_data(seed)
        found = manifest_mod.problems(data)
        if found:
            sys.exit(f"layout_study: manifest for seed {seed} is invalid: {found}")
        path = write_once(EXPERIMENTS / f"{data['experiment_id']}.json", json.dumps(data, indent=2) + "\n")
        print(f"wrote {path.relative_to(ROOT)}")

    ntraces = len(json.loads(SOURCE.read_text())["traces"])
    tasks = len(POLICIES) * ntraces
    root = results_dir()
    hours, longest, found = seed1_cost(root)
    per_seed = sum(hours.values())
    print(f"\nEach seed: {tasks} one-CPU tasks ({len(POLICIES)} policies x {ntraces} traces) at {WARMUP_M}M + {SIM_M}M.")
    if found:
        print(f"From seed 1's {found} runs: about {per_seed:.1f} CPU-hours per seed "
              f"({', '.join(f'{p} {h:.1f}' for p, h in hours.items())}), {per_seed * len(SEEDS):.0f} for all "
              f"{len(SEEDS)} seeds; the longest task took {longest / 60:.0f} min.")
    print(f"At most {ARRAY_LIMIT} tasks per array run at once, so {ARRAY_LIMIT * len(SEEDS)} for all three.")
    command = "    sbatch --array={} --time=" + SLURM_TIME + " --export=ALL,MANIFEST={} slurm/calibrate_array.sbatch"
    print("\nOnly once approved, commit, then submit from ~/AFAR_HPC on coe-hpc3 (g17). First one canary task:")
    print(f'    export TARGETS="{TARGETS}"')
    print(command.format("0", experiment_id(SEEDS[0])))
    print(f"Its record, calibration/{experiment_id(SEEDS[0])}/builtin-lru/<first trace>.json, should be completed, with "
          f"env.base_config_sha256 {results.sha256_bytes(config_path(SEEDS[0]).read_bytes())[:12]}... Then the rest:")
    for i, seed in enumerate(SEEDS):
        print(command.format(f"{1 if i == 0 else 0}-{tasks - 1}%{ARRAY_LIMIT}", experiment_id(seed)))
    print("Then: python -m evaluator.layout_study --analyze --json $AFAR_RESULTS/calibration/layout-study-v1.json")


# --- reading runs -------------------------------------------------------------

def load_record(run_dir, trace):
    path = Path(run_dir) / f"{trace}.json"
    if not path.exists():
        return None
    rec = json.loads(path.read_text())
    return rec if rec.get("status") == "completed" else None


def heartbeats(log_path):
    """{position in M: (instructions, cycles)}, counted from the start of warmup, from ChampSim's log:
    the end of warmup, each heartbeat after it, and the end of the run."""
    points, warm = {}, None
    with open(log_path, errors="replace") as log:
        for line in log:
            m = HB.match(line)
            if not m:
                continue
            kind, ins, cyc = m.group(1), int(m.group(2)), int(m.group(3))
            if kind == "Warmup finished":
                warm = (ins, cyc)
                points[round(ins / 1e6)] = warm
            elif kind.startswith("Simulation"):          # counted from the end of warmup
                if warm:
                    end = (warm[0] + ins, warm[1] + cyc)
                    points[round(end[0] / 1e6)] = end
            elif warm and ins > warm[0]:
                points.setdefault(round(ins / 1e6), (ins, cyc))
    return points


def ipc_between(points, a, b):
    if a not in points or b not in points:
        return None
    (i0, c0), (i1, c1) = points[a], points[b]
    return (i1 - i0) / (c1 - c0) if c1 > c0 else None


def load_points(root, rel, trace):
    rec = load_record(root / rel, trace)
    if not rec:
        return None
    log = (rec.get("logs") or {}).get("run_log")
    if not log or not Path(log).exists():
        log = root / rel / "raw" / f"{trace}.log"
    return heartbeats(log) if Path(log).exists() else None


def collect(root, traces):
    """seed -> policy -> trace -> heartbeat points (None if missing), and the history runs."""
    runs = {seed: {p: {t: load_points(root, rel, t) for t in traces} for p, rel in run_dirs(seed).items()}
            for seed in (STOCK_SEED,) + SEEDS}
    history = {p: {t: load_points(root, rel, t) for t in traces} for p, rel in HISTORY_DIRS.items()}
    return runs, history


# --- analysis -----------------------------------------------------------------

def spread(values):
    """(max - min) / mean, in percent; None with fewer than two values."""
    values = [v for v in values if v is not None]
    return 100 * (max(values) - min(values)) / statistics.mean(values) if len(values) >= 2 else None


def sd_pct(values):
    values = [v for v in values if v is not None]
    return 100 * statistics.stdev(values) / statistics.mean(values) if len(values) >= 2 else None


def geomean(values):
    return math.exp(sum(math.log(v) for v in values) / len(values))


def analyze(runs, history, traces, seeds):
    """Every number the report prints, as plain data."""
    a, b = WARMUP_M, WARMUP_M + SIM_M
    ipc = {s: {p: {t: ipc_between(runs[s][p][t], a, b) if runs[s][p][t] else None for t in traces}
               for p in POLICIES} for s in seeds}

    def speedup(s, p, t, lo=a, hi=b):
        rp, rl = runs[s][p][t], runs[s]["lru"][t]
        x, y = (ipc_between(rp, lo, hi) if rp else None), (ipc_between(rl, lo, hi) if rl else None)
        return x / y if x and y else None

    out = {"seeds": list(seeds), "traces": list(traces), "missing": [], "layout": {}, "suite": {},
           "length": {}, "history": {}}
    out["missing"] = [f"seed {s} {p} {t}" for s in seeds for p in POLICIES for t in traces if not runs[s][p][t]]

    for t in traces:
        row = {"ipc_spread": {p: spread([ipc[s][p][t] for s in seeds]) for p in POLICIES},
               "ipc_sd": {p: sd_pct([ipc[s][p][t] for s in seeds]) for p in POLICIES},
               "speedup": {p: {s: speedup(s, p, t) for s in seeds} for p in CONTENDERS}}
        row["speedup_spread"] = {p: spread(list(row["speedup"][p].values())) for p in CONTENDERS}
        out["layout"][t] = row

    for s in seeds:
        out["suite"][s] = {}
        for p in CONTENDERS:
            vals = [speedup(s, p, t) for t in traces]
            out["suite"][s][p] = geomean(vals) if all(vals) else None
    complete = [s for s in seeds if all(out["suite"][s][p] for p in CONTENDERS)]
    out["order"] = {s: sorted(CONTENDERS, key=lambda p: -out["suite"][s][p]) for s in complete}
    out["suite_spread"] = {p: spread([out["suite"][s][p] for s in complete]) for p in CONTENDERS}

    for n in LENGTHS_M:
        lru = [spread([ipc_between(runs[s]["lru"][t], a, a + n) if runs[s]["lru"][t] else None for s in seeds])
               for t in traces]
        sp = [spread([speedup(s, p, t, a, a + n) for s in seeds]) for t in traces for p in CONTENDERS]
        lru, sp = [v for v in lru if v is not None], [v for v in sp if v is not None]
        out["length"][n] = {"lru_ipc_spread": statistics.mean(lru) if lru else None,
                            "speedup_spread": statistics.mean(sp) if sp else None}

    lo, hi = HISTORY_M
    for t in traces:
        row = {}
        for p in POLICIES:
            short, long_ = runs[STOCK_SEED][p][t], history[p][t]
            x = ipc_between(short, lo, hi) if short else None
            y = ipc_between(long_, lo, hi) if long_ else None
            layout = spread([ipc_between(runs[s][p][t], lo, hi) if runs[s][p][t] else None for s in seeds])
            row[p] = {"history_diff": 100 * abs(x / y - 1) if x and y else None, "layout_spread": layout}
        sp = {}
        for p in CONTENDERS:
            x = speedup(STOCK_SEED, p, t, lo, hi)
            hp, hl = history[p][t], history["lru"][t]
            y = ipc_between(hp, lo, hi) / ipc_between(hl, lo, hi) if hp and hl else None
            sp[p] = {"history_diff": 100 * abs(x / y - 1) if x and y else None,
                     "layout_spread": spread([speedup(s, p, t, lo, hi) for s in seeds])}
        out["history"][t] = {"ipc": row, "speedup": sp}
    return out


def fmt(v, width=7, digits=2, suffix="%"):
    return f"{v:>{width - len(suffix)}.{digits}f}{suffix}" if v is not None else f"{'-':>{width}}"


def report(out):
    seeds, traces = out["seeds"], out["traces"]
    short = {t: t.split("_")[0] for t in traces}
    print(f"Layout study: seeds {', '.join(map(str, seeds))} at {WARMUP_M}M + {SIM_M}M on {len(traces)} traces.")
    if out["missing"]:
        print(f"{len(out['missing'])} runs missing or not completed (left out below): "
              + ", ".join(out["missing"][:8]) + (" ..." if len(out["missing"]) > 8 else ""))

    print("\n1. IPC across layouts: (max - min) / mean over the seeds")
    print("   " + "trace".ljust(12) + "".join(p.rjust(11) for p in POLICIES))
    for t in traces:
        print("   " + short[t].ljust(12) + "".join(fmt(out["layout"][t]["ipc_spread"][p], 11) for p in POLICIES))

    print("\n2. Speedup over LRU across layouts (paired: each seed's policy over the same seed's LRU)")
    print("   " + "trace".ljust(12) + "".join(p.rjust(11) for p in CONTENDERS))
    for t in traces:
        print("   " + short[t].ljust(12) + "".join(fmt(out["layout"][t]["speedup_spread"][p], 11) for p in CONTENDERS))

    print("\n3. 14-trace geomean speedup over LRU, by seed")
    print("   " + "seed".ljust(12) + "".join(p.rjust(11) for p in CONTENDERS) + "   order")
    for s in seeds:
        row = out["suite"][s]
        print("   " + str(s).ljust(12) + "".join(fmt(100 * (row[p] - 1) if row[p] else None, 11) for p in CONTENDERS)
              + ("   " + " > ".join(out["order"][s]) if s in out["order"] else ""))
    print("   " + "spread".ljust(12) + "".join(fmt(out["suite_spread"][p], 11) for p in CONTENDERS))

    print("\n4. Spread by simulated length (mean over traces): does a longer run average layout out?")
    print("   " + "simulated".ljust(12) + "LRU IPC".rjust(11) + "speedup".rjust(11))
    for n, row in out["length"].items():
        print("   " + f"{n}M".ljust(12) + fmt(row["lru_ipc_spread"], 11) + fmt(row["speedup_spread"], 11))

    lo, hi = HISTORY_M
    print(f"\n5. Trace {lo}M-{hi}M: warmup history (20M against 50M of warmup, seed 1) beside layout (across seeds)")
    cols = (("ipc", "lru", "LRU IPC"), ("ipc", "mockingjay", "Mockingjay IPC"))
    print("   " + "trace".ljust(12) + "".join(f"{name}: history / layout".rjust(34) for _, _, name in cols)
          + "speedup, mean of 4: history / layout".rjust(40))
    for t in traces:
        cells = [f"{fmt(out['history'][t][k][p]['history_diff'], 9)} /{fmt(out['history'][t][k][p]['layout_spread'], 9)}"
                 .rjust(34) for k, p, _ in cols]
        sp = out["history"][t]["speedup"].values()
        h = [r["history_diff"] for r in sp if r["history_diff"] is not None]
        l_ = [r["layout_spread"] for r in sp if r["layout_spread"] is not None]
        cells.append(f"{fmt(statistics.mean(h) if h else None, 9)} /{fmt(statistics.mean(l_) if l_ else None, 9)}".rjust(40))
        print("   " + short[t].ljust(12) + "".join(cells))
    for kind in ("ipc", "speedup"):
        pairs = [(r["history_diff"], r["layout_spread"]) for t in traces for r in out["history"][t][kind].values()
                 if r["history_diff"] is not None and r["layout_spread"] is not None]
        if pairs:
            print(f"   {kind}, mean over traces and policies: history {statistics.mean(h for h, _ in pairs):.2f}%, "
                  f"layout {statistics.mean(l for _, l in pairs):.2f}%")


# --- smoke test -----------------------------------------------------------------

def smoke(trace_id, cxx, jobs, warmup, sim, workdir=None):
    """Seed 2 against seed 1: LRU builds with each configuration, the same short run, different cycles.
    Run plan first (it writes the seed configs). Two full builds and two short runs: a few minutes."""
    if not config_path(2).exists():
        sys.exit("layout_study: run --plan first (it writes the seed configurations)")
    manifest = manifest_mod.Manifest(SOURCE)
    trace = next((t for t in manifest["traces"] if t["id"] == trace_id), None)
    if trace is None:
        sys.exit(f"layout_study: no trace {trace_id} in {SOURCE.name}")
    work = Path(tempfile.mkdtemp(prefix="layout-smoke-", dir=workdir))
    cycles = {}
    for seed in (STOCK_SEED, 2):
        tree = cb.prepare_tree(work / f"tree-seed{seed}")
        cfg = cb.configure(tree, cb.candidate_config("lru", base_config=config_path(seed)), work / f"bin-seed{seed}")
        if not cfg.ok:
            sys.exit(f"config.sh failed for seed {seed}:\n{cfg.log[-2000:]}")
        made = cb.build(tree, cxx, jobs, 1800)
        if not made.ok:
            sys.exit(f"build failed for seed {seed}:\n{made.log[-3000:]}")
        vmem = re.search(r"^vmem\{\n(.+)\n\}", (tree / ".csconfig" / "core_inst.cc.inc").read_text(), re.MULTILINE)
        seed_ok = bool(vmem) and vmem.group(1).strip().split(",")[-1].strip() == str(seed)
        out_json, log = work / f"seed{seed}.json", work / f"seed{seed}.log"
        ran = cb.run(work / f"bin-seed{seed}" / "champsim", manifest.trace_path(trace), warmup, sim, out_json, log,
                     timeout=1800, cwd=work)
        if not ran.ok:
            sys.exit(f"run failed for seed {seed}:\n{ran.log[-2000:]}")
        metrics = results.champsim_metrics(out_json)
        cycles[seed] = metrics["cycles"]
        if not seed_ok:
            sys.exit(f"seed {seed}: the generated VirtualMemory arguments don't end in seed {seed}: {vmem and vmem.group(1)}")
        print(f"seed {seed}: built in {made.seconds:.0f}s, VirtualMemory seed {seed}; "
              f"{trace_id} {warmup:,} + {sim:,}: {metrics['cycles']:,} cycles, IPC {metrics['ipc']:.4f}")
    differ = cycles[STOCK_SEED] != cycles[2]
    print(f"{'PASS' if differ else 'FAIL'}: seed 2 {'changes' if differ else 'does not change'} the cycles "
          f"({cycles[2] - cycles[STOCK_SEED]:+,}). Work directory: {work}")
    return 0 if differ else 1


# --- self-test ------------------------------------------------------------------

def selftest():
    failures = []

    def check(name, ok):
        print(f"  {'ok  ' if ok else 'FAIL'} {name}")
        if not ok:
            failures.append(name)

    base = cb.BASE_CONFIG.read_text().splitlines()
    seeded = seed_config_text(3).splitlines()
    changed = [(x, y) for x, y in zip(base, seeded) if x != y]
    check("a seed config differs from the stock one in one line, the seed",
          len(base) == len(seeded) and changed == [(changed[0][0], changed[0][0].replace("1", "3"))])
    check("the stock seed's config is baseline.json", config_path(1) == cb.BASE_CONFIG)
    data = manifest_data(2)
    check("a study manifest is valid", manifest_mod.problems(data) == [])
    src = json.loads(SOURCE.read_text())
    check("a study manifest keeps crc2-evolve-v1's traces and length",
          data["traces"] == src["traces"] and data["simulation"] == src["simulation"])
    check("seeds/mockingjay.h's directory is the mj1 seed's", mockingjay_dir() == "89b4e98155c5361e")

    with tempfile.TemporaryDirectory() as tmp:
        log = Path(tmp) / "run.log"
        log.write_text("Heartbeat CPU 0 instructions: 10000002 cycles: 5000000 heartbeat IPC: 2\n"
                       "Warmup finished CPU 0 instructions: 20000003 cycles: 9000000 cumulative IPC: 2\n"
                       "Heartbeat CPU 0 instructions: 30000004 cycles: 19000000 heartbeat IPC: 1\n"
                       "Simulation finished CPU 0 instructions: 20000001 cycles: 21000000 cumulative IPC: 1\n")
        pts = heartbeats(log)
        check("heartbeats: warmup end, heartbeats after it, and the end of the run",
              sorted(pts) == [20, 30, 40] and pts[40] == (40000004, 30000000))
        check("ipc between two positions", abs(ipc_between(pts, 30, 40) - 10000000 / 11000000) < 1e-12)

    check("spread is (max - min) / mean", abs(spread([1.0, 1.1, 0.9]) - 20.0) < 1e-9 and spread([1.0]) is None)
    check("geomean", abs(geomean([1.0, 4.0]) - 2.0) < 1e-12)

    # a tiny synthetic study: two traces, LRU at IPC 1, each policy +10% under seed 1 and +12% under seed 2
    traces = ["a_1B", "b_2B"]

    def run(ipc, warm=20, total=70):
        pts = {warm: (warm * 10**6, warm * 10**6)}
        for m in range(warm + 10, total + 1, 10):
            pts[m] = (m * 10**6, pts[warm][1] + int((m - warm) * 10**6 / ipc))
        return pts
    seeds = (1, 2)
    runs = {s: {p: {t: run(1.0 if p == "lru" else (1.10 if s == 1 else 1.12)) for t in traces} for p in POLICIES}
            for s in seeds}
    history = {p: {t: run(1.0 if p == "lru" else 1.10, warm=50, total=250) for t in traces} for p in POLICIES}
    out = analyze(runs, history, traces, seeds)
    check("synthetic: LRU IPC doesn't move with the seed", out["layout"]["a_1B"]["ipc_spread"]["lru"] == 0.0)
    check("synthetic: speedup spread is 0.02 / 1.11", abs(out["layout"]["a_1B"]["speedup_spread"]["ship"] - 2 / 1.11) < 1e-4)
    check("synthetic: suite geomean per seed", abs(out["suite"][2]["ship"] - 1.12) < 1e-6)
    check("synthetic: no history difference when the runs agree", out["history"]["b_2B"]["ipc"]["ship"]["history_diff"] < 1e-6
          and out["history"]["b_2B"]["speedup"]["ship"]["history_diff"] < 1e-6)
    check("synthetic: nothing missing", out["missing"] == [])
    print("selftest:", "PASS" if not failures else f"FAIL ({len(failures)})")
    return 1 if failures else 0


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    which = parser.add_mutually_exclusive_group(required=True)
    which.add_argument("--plan", action="store_true", help="write the seed configs and manifests; print the commands")
    which.add_argument("--analyze", action="store_true", help="report from the records that exist")
    which.add_argument("--smoke", action="store_true", help="seed 2 against seed 1 on one short run, on this host")
    which.add_argument("--selftest", action="store_true")
    parser.add_argument("--json", help="with --analyze: also write the numbers to this file")
    parser.add_argument("--trace", default="astar_163B", help="with --smoke (default astar_163B)")
    parser.add_argument("--warmup", type=int, default=1_000_000, help="with --smoke")
    parser.add_argument("--simulation", type=int, default=2_000_000, help="with --smoke")
    parser.add_argument("--cxx", default=os.environ.get("AFAR_CXX", "g++"))
    parser.add_argument("--jobs", type=int, default=4)
    parser.add_argument("--workdir", help="with --smoke: where to build (default the system temp directory)")
    args = parser.parse_args()
    if args.selftest:
        return selftest()
    if args.plan:
        plan()
        return 0
    if args.smoke:
        return smoke(args.trace, args.cxx, args.jobs, args.warmup, args.simulation, args.workdir)
    traces = [t["id"] for t in json.loads(SOURCE.read_text())["traces"]]
    seeds = (STOCK_SEED,) + SEEDS
    runs, history = collect(results_dir(), traces)
    out = analyze(runs, history, traces, seeds)
    report(out)
    if args.json:
        Path(args.json).write_text(json.dumps(out, indent=2) + "\n")
        print(f"\nwrote {args.json}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
