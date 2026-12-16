"""Run statistics (M1, M5): what ChampSim measured in each run, beyond the record's five metrics.

    python -m evaluator.run_stats --build [--out P]     one row per run under $AFAR_RESULTS (a minute or two)
    python -m evaluator.run_stats --show DIR [--table P] the rows for one run directory, readably
    python -m evaluator.run_stats --compare A B         A's speedup over B per trace and per 10M segment (M5)
    python -m evaluator.run_stats --selftest            (seconds)

A record (schema 1, evaluator/results.py) keeps IPC, instructions, cycles, and the LLC's demand
MPKI and hit rate. Every run also left ChampSim's full statistics (raw/<trace>.champsim.json)
and its log (raw/<trace>.log), which prints a heartbeat every 10M instructions. This tool reads
both into one derived table, and changes no record and no score:

  stats     the region of interest's counts: for the L1D, L2C and LLC, hits, misses and merged
            misses by access type, and the average miss latency; DRAM row-buffer hits and misses
            for reads (RQ) and writes (WQ), and bus congestion; branch mispredictions
  warmup    instructions and cycles at the end of warmup, counted from the start of the run
  timeline  instructions and cycles since the end of warmup, at each heartbeat after it and at
            the end of the run. Any window's IPC comes from two points, such as each 10M
            segment's (M5): segment_ipc() below
  wall      seconds spent warming up and simulating, from the log

The table is $AFAR_RESULTS/analysis/run-stats-v1.jsonl, one JSON object per (run directory,
trace). A run directory holds <trace>.json records and a raw/ directory, as every baseline,
calibration and evaluation directory does. Rows name it relative to $AFAR_RESULTS.

Access types, as ChampSim counts them at each level:
  LOAD, RFO     demand reads and reads for ownership (the record's demand MPKI uses these)
  WRITE         writebacks from the level above (at the LLC, dirty lines the L2 evicted)
  TRANSLATION   page-table walks
  PREFETCH      zero here: no prefetchers are configured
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

TABLE_VERSION = 1
TABLE_NAME = f"run-stats-v{TABLE_VERSION}.jsonl"
CACHES = {"L1D": "cpu0_L1D", "L2C": "cpu0_L2C", "LLC": "LLC"}
TYPES = ("LOAD", "RFO", "WRITE", "TRANSLATION", "PREFETCH")
OUTCOMES = {"hit": "hit", "miss": "miss", "miss_merge": "merge"}
RECORD_KEYS = ("experiment_id", "campaign_id", "candidate_id", "generation", "status", "ipc")
ENV_KEYS = ("base_config_sha256", "cxx_version", "hostname", "project_git_commit")
LINE = re.compile(r"^(Heartbeat|Warmup finished|Simulation finished|Simulation complete) CPU 0 "
                  r"instructions: (\d+) cycles: (\d+)")
TIME = re.compile(r"Simulation time: (\d+) hr (\d+) min (\d+) sec")


# --- reading one run ----------------------------------------------------------

def raw_stats(json_path):
    """Flat counts from the ROI section of a ChampSim --json file (the last simulation in it)."""
    roi = json.loads(Path(json_path).read_text())[-1]["roi"]
    core = roi["cores"][0]
    out = {"instructions": int(core["instructions"]), "cycles": int(core["cycles"])}
    out["ipc"] = out["instructions"] / out["cycles"] if out["cycles"] else None
    for name, key in CACHES.items():
        cache = roi.get(key)
        if cache is None:
            continue
        low = name.lower()
        for t in TYPES:
            for field, short in OUTCOMES.items():
                out[f"{low}_{t.lower()}_{short}"] = int(sum(cache.get(t, {}).get(field, [0])))
        out[f"{low}_miss_latency"] = cache.get("miss latency")
    channels = roi.get("DRAM") or []
    for queue in ("RQ", "WQ"):
        for kind in ("HIT", "MISS"):
            out[f"dram_{queue.lower()}_row_{kind.lower()}"] = sum(int(c.get(f"{queue} ROW_BUFFER_{kind}", 0))
                                                                 for c in channels)
    congested = [c["AVG DBUS CONGESTED CYCLE"] for c in channels if c.get("AVG DBUS CONGESTED CYCLE") is not None]
    out["dram_dbus_congested"] = statistics.mean(congested) if congested else None
    out["branch_mispredicts"] = int(sum((core.get("mispredict") or {}).values()))
    out["rob_at_mispredict"] = core.get("Avg ROB occupancy at mispredict")
    return out


def read_log(log_path):
    """(warmup, timeline, wall) from a ChampSim log; warmup and timeline are None if it has no warmup end.

    warmup    [instructions, cycles] at the end of warmup, from the start of the run
    timeline  [[instructions, cycles], ...] since the end of warmup: each heartbeat after it, then the end
    wall      {"warmup_s", "sim_s"}, or None without the simulation-time stamps
    """
    warm, timeline, end, warm_s, end_s = None, [], None, None, None
    with open(log_path, errors="replace") as log:
        for line in log:
            m = LINE.match(line)
            if not m:
                continue
            kind, ins, cyc = m.group(1), int(m.group(2)), int(m.group(3))
            t = TIME.search(line)
            secs = int(t.group(1)) * 3600 + int(t.group(2)) * 60 + int(t.group(3)) if t else None
            if kind == "Warmup finished":
                warm, warm_s = [ins, cyc], secs
            elif kind.startswith("Simulation"):       # ChampSim counts these from the end of warmup
                end, end_s = [ins, cyc], secs
            elif warm and ins > warm[0]:
                timeline.append([ins - warm[0], cyc - warm[1]])
    if not warm or not end:
        return None, None, None
    if not timeline or timeline[-1][0] < end[0]:
        timeline.append(end)
    wall = {"warmup_s": warm_s, "sim_s": end_s - warm_s} if warm_s is not None and end_s is not None else None
    return warm, timeline, wall


def row_for(root, run_dir, trace):
    """One table row for (run directory, trace)."""
    raw = run_dir / "raw"
    row = {"table_version": TABLE_VERSION, "dir": str(run_dir.relative_to(root)), "trace": trace,
           "record": None, "stats": None, "warmup": None, "timeline": None, "wall": None, "problems": []}
    rec_path = run_dir / f"{trace}.json"
    if rec_path.exists():
        try:
            rec = json.loads(rec_path.read_text())
            row["record"] = {k: rec.get(k) for k in RECORD_KEYS}
            row["record"].update({k: (rec.get("env") or {}).get(k) for k in ENV_KEYS})
        except (OSError, ValueError) as e:
            row["problems"].append(f"record unreadable: {e}")
    try:
        row["stats"] = raw_stats(raw / f"{trace}.champsim.json")
    except (OSError, ValueError, KeyError, IndexError, TypeError) as e:
        row["problems"].append(f"stats unreadable: {type(e).__name__}: {e}")
    log = raw / f"{trace}.log"
    if log.exists():
        row["warmup"], row["timeline"], row["wall"] = read_log(log)
        if row["timeline"] is None:
            row["problems"].append("log has no warmup end or no simulation end")
    else:
        row["problems"].append("no log")
    st, rec = row["stats"], row["record"]
    if st and rec and rec.get("ipc") is not None and st["ipc"] is not None and abs(st["ipc"] - rec["ipc"]) > 1e-12:
        row["problems"].append(f"record IPC {rec['ipc']} differs from the raw file's {st['ipc']}")
    if st and row["timeline"] and row["timeline"][-1] != [st["instructions"], st["cycles"]]:
        row["problems"].append("the log's end differs from the raw file's instructions and cycles")
    return row


def run_traces(run_dir):
    return sorted(p.name[:-len(".champsim.json")] for p in (run_dir / "raw").glob("*.champsim.json"))


def find_run_dirs(root):
    """Every directory under root with a raw/ directory of ChampSim JSON, skipping the analysis output."""
    found = []
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = sorted(d for d in dirnames if not (Path(dirpath) == root and d == "analysis"))
        if Path(dirpath).name == "raw" and any(f.endswith(".champsim.json") for f in filenames):
            found.append(Path(dirpath).parent)
            dirnames[:] = []
    return sorted(found)


def build(root, out_path):
    rows, problems = 0, 0
    tmp = out_path.with_name(out_path.name + ".tmp")
    out_path.parent.mkdir(parents=True, exist_ok=True)
    with open(tmp, "w") as out:
        for run_dir in find_run_dirs(root):
            for trace in run_traces(run_dir):
                row = row_for(root, run_dir, trace)
                out.write(json.dumps(row, separators=(",", ":")) + "\n")
                rows += 1
                if row["problems"]:
                    problems += 1
                    print(f"  {row['dir']} {trace}: {'; '.join(row['problems'])}", file=sys.stderr)
    tmp.replace(out_path)
    print(f"wrote {out_path}: {rows} rows, {problems} with problems")
    return rows, problems


# --- using the table ------------------------------------------------------------

def load_table(path):
    """{(dir, trace): row}."""
    table = {}
    with open(path) as f:
        for line in f:
            row = json.loads(line)
            table[(row["dir"], row["trace"])] = row
    return table


def points(row):
    """{position in simulated millions: (instructions, cycles)}, with 0 at the end of warmup."""
    if not row or not row.get("timeline"):
        return None
    pts = {0: (0, 0)}
    for ins, cyc in row["timeline"]:
        pts.setdefault(round(ins / 1e6), (ins, cyc))
    return pts


def ipc_window(row, a, b, from_start=False):
    """IPC between simulated positions a and b (millions); with from_start, positions count warmup too."""
    pts = points(row)
    if pts is None:
        return None
    if from_start:
        w = round(row["warmup"][0] / 1e6)
        a, b = a - w, b - w
    if a not in pts or b not in pts:
        return None
    (i0, c0), (i1, c1) = pts[a], pts[b]
    return (i1 - i0) / (c1 - c0) if c1 > c0 else None


def segment_ipc(row, size=10):
    """[(start, end, ipc)] for consecutive simulated segments of `size` million instructions."""
    pts = points(row)
    if pts is None:
        return []
    last = max(pts)
    return [(a, a + size, ipc_window(row, a, a + size)) for a in range(0, last - size + 1, size)]


def rates(stats):
    """Per-kilo-instruction rates and ratios from a row's stats."""
    ki = stats["instructions"] / 1000.0

    def acc(level, *types):
        return sum(stats.get(f"{level}_{t}_{o}", 0) for t in types for o in ("hit", "miss"))

    def miss(level, *types):
        return sum(stats.get(f"{level}_{t}_miss", 0) for t in types)

    out = {"ipc": stats["ipc"],
           "llc_demand_mpki": miss("llc", "load", "rfo") / ki,
           "llc_demand_apki": acc("llc", "load", "rfo") / ki,
           "llc_writeback_apki": acc("llc", "write") / ki,
           "llc_writeback_mpki": miss("llc", "write") / ki,
           "llc_translation_mpki": miss("llc", "translation") / ki,
           "l2c_demand_mpki": miss("l2c", "load", "rfo") / ki,
           "l1d_demand_mpki": miss("l1d", "load", "rfo") / ki,
           "llc_miss_latency": stats.get("llc_miss_latency"),
           "l2c_miss_latency": stats.get("l2c_miss_latency"),
           "branch_mpki": stats["branch_mispredicts"] / ki}
    rq = stats["dram_rq_row_hit"] + stats["dram_rq_row_miss"]
    wq = stats["dram_wq_row_hit"] + stats["dram_wq_row_miss"]
    out["dram_rq_row_hit_rate"] = stats["dram_rq_row_hit"] / rq if rq else None
    out["dram_wq_row_hit_rate"] = stats["dram_wq_row_hit"] / wq if wq else None
    out["dram_dbus_congested"] = stats.get("dram_dbus_congested")
    return out


def table_path(arg=None):
    if arg:
        return Path(arg)
    return results_dir() / "analysis" / TABLE_NAME


def results_dir():
    value = os.environ.get("AFAR_RESULTS")
    if not value:
        sys.exit("run_stats: AFAR_RESULTS is not set; source env/site.sh first")
    return Path(value)


def show(run_dir, table):
    rows = sorted((r for (d, _), r in table.items() if d == run_dir.rstrip("/")), key=lambda r: r["trace"])
    if not rows:
        print(f"no rows for {run_dir} (name it relative to $AFAR_RESULTS)")
        return 1
    print(f"{'trace':18s} {'IPC':>6s} {'dMPKI':>6s} {'wbAPKI':>6s} {'LLClat':>6s} {'rowhit':>6s}  10M segment IPCs")
    for r in rows:
        if not r["stats"]:
            print(f"{r['trace']:18s} ({'; '.join(r['problems'])})")
            continue
        q = rates(r["stats"])
        segs = " ".join(f"{ipc:.3f}" for _, _, ipc in segment_ipc(r) if ipc)
        hit = f"{q['dram_rq_row_hit_rate']:.3f}" if q["dram_rq_row_hit_rate"] is not None else "-"
        lat = f"{q['llc_miss_latency']:.0f}" if q["llc_miss_latency"] is not None else "-"
        print(f"{r['trace']:18s} {q['ipc']:6.3f} {q['llc_demand_mpki']:6.2f} {q['llc_writeback_apki']:6.2f} "
              f"{lat:>6s} {hit:>6s}  {segs}")
    return 0


def compare_rows(rows_a, rows_b, size=10):
    """{trace: {"whole": %, "segments": [(start, end, %)], "mpki": (a, b)}} for traces both have:
    A's speedup over B, (IPC_A / IPC_B - 1) in percent, over the whole run and each segment (M5)."""
    out = {}
    for trace in sorted(set(rows_a) & set(rows_b)):
        a, b = rows_a[trace], rows_b[trace]
        if not (a["stats"] and b["stats"]):
            continue
        segs_b = {(x, y): ipc for x, y, ipc in segment_ipc(b, size)}
        segs = [(x, y, 100 * (ipc / segs_b[(x, y)] - 1)) for x, y, ipc in segment_ipc(a, size)
                if ipc and segs_b.get((x, y))]
        out[trace] = {"whole": 100 * (a["stats"]["ipc"] / b["stats"]["ipc"] - 1), "segments": segs,
                      "mpki": (rates(a["stats"])["llc_demand_mpki"], rates(b["stats"])["llc_demand_mpki"])}
    return out


def rows_of(table, run_dir):
    run_dir = run_dir.rstrip("/")
    return {t: r for (d, t), r in table.items() if d == run_dir}


def compare(dir_a, dir_b, table, size=10):
    rows_a, rows_b = rows_of(table, dir_a), rows_of(table, dir_b)
    out = compare_rows(rows_a, rows_b, size)
    if not out:
        print(f"no traces in common between {dir_a} ({len(rows_a)} rows) and {dir_b} ({len(rows_b)} rows)")
        return 1
    print(f"A = {dir_a}\nB = {dir_b}\nA's speedup over B, %: the whole run, then each {size}M simulated segment")
    print(f"{'trace':18s} {'whole':>7s} {'MPKI A':>7s} {'MPKI B':>7s}  segments")
    logs = []
    for trace, c in out.items():
        logs.append(math.log(1 + c["whole"] / 100))
        segs = " ".join(f"{v:+.2f}" for _, _, v in c["segments"])
        print(f"{trace:18s} {c['whole']:+7.2f} {c['mpki'][0]:7.2f} {c['mpki'][1]:7.2f}  {segs}")
    print(f"{'geomean':18s} {100 * (math.exp(sum(logs) / len(logs)) - 1):+7.3f}  over {len(logs)} traces")
    return 0


# --- selftest ---------------------------------------------------------------------

def _fake_raw(instructions, cycles, llc_load_miss=300):
    cache = {t: {"hit": [10], "miss": [5], "miss_merge": [1]} for t in TYPES}
    llc = json.loads(json.dumps(cache))
    llc["LOAD"]["miss"] = [llc_load_miss]
    llc["miss latency"] = 200.5
    return [{"name": "Simulation", "roi": {
        "DRAM": [{"RQ ROW_BUFFER_HIT": 7, "RQ ROW_BUFFER_MISS": 3, "WQ ROW_BUFFER_HIT": 1, "WQ ROW_BUFFER_MISS": 1,
                  "AVG DBUS CONGESTED CYCLE": 4.0}] * 2,
        "LLC": llc, "cpu0_L2C": dict(cache, **{"miss latency": 50.0}), "cpu0_L1D": dict(cache, **{"miss latency": 9.0}),
        "cores": [{"instructions": instructions, "cycles": cycles, "Avg ROB occupancy at mispredict": 20.0,
                   "mispredict": {"BRANCH_CONDITIONAL": 90, "BRANCH_RETURN": 10}}]}}]


def selftest():
    failures = []

    def check(name, ok):
        print(f"  {'ok  ' if ok else 'FAIL'} {name}")
        if not ok:
            failures.append(name)

    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        run = root / "evaluations" / "x" / "champsim_ipc" / "abc"
        (run / "raw").mkdir(parents=True)
        (run / "raw" / "t_1B.champsim.json").write_text(json.dumps(_fake_raw(30000001, 60000000)))
        (run / "raw" / "t_1B.log").write_text(
            "Heartbeat CPU 0 instructions: 10000002 cycles: 5000000 heartbeat IPC: 2 cumulative IPC: 2 "
            "(Simulation time: 00 hr 00 min 10 sec)\n"
            "Warmup finished CPU 0 instructions: 20000003 cycles: 9000000 cumulative IPC: 2 "
            "(Simulation time: 00 hr 00 min 20 sec)\n"
            "Heartbeat CPU 0 instructions: 30000004 cycles: 29000000 heartbeat IPC: 0.5 cumulative IPC: 0.5 "
            "(Simulation time: 00 hr 01 min 00 sec)\n"
            "Heartbeat CPU 0 instructions: 40000004 cycles: 49000000 heartbeat IPC: 0.5 cumulative IPC: 0.5 "
            "(Simulation time: 00 hr 01 min 40 sec)\n"
            "Simulation finished CPU 0 instructions: 30000001 cycles: 60000000 cumulative IPC: 0.5 "
            "(Simulation time: 00 hr 02 min 20 sec)\n")
        (run / "t_1B.json").write_text(json.dumps({"experiment_id": "x", "candidate_id": "abc", "status": "completed",
                                                   "ipc": 30000001 / 60000000, "env": {"hostname": "c1"}}))
        broken = root / "calibration" / "y" / "builtin-lru"
        (broken / "raw").mkdir(parents=True)
        (broken / "raw" / "t_1B.champsim.json").write_text("{not json")
        (root / "analysis" / "raw").mkdir(parents=True)          # output directory: never scanned
        (root / "analysis" / "raw" / "z.champsim.json").write_text("[]")

        check("finds run directories, skipping analysis/", find_run_dirs(root) == [broken, run])
        out = root / "analysis" / TABLE_NAME
        rows, problems = build(root, out)
        check("one row per (directory, trace), the broken one flagged", rows == 2 and problems == 1)
        table = load_table(out)
        r = table[("evaluations/x/champsim_ipc/abc", "t_1B")]
        check("no problems on the good run", r["problems"] == [])
        check("record fields kept", r["record"]["candidate_id"] == "abc" and r["record"]["hostname"] == "c1")
        check("counts by cache, type and outcome", r["stats"]["llc_load_miss"] == 300 and r["stats"]["l2c_write_merge"] == 1)
        check("DRAM channels summed", r["stats"]["dram_rq_row_hit"] == 14 and r["stats"]["dram_dbus_congested"] == 4.0)
        check("mispredicts summed", r["stats"]["branch_mispredicts"] == 100)
        check("warmup end from the start of the run", r["warmup"] == [20000003, 9000000])
        check("timeline since warmup, ending at the run's end",
              r["timeline"] == [[10000001, 20000000], [20000001, 40000000], [30000001, 60000000]])
        check("wall time split", r["wall"] == {"warmup_s": 20, "sim_s": 120})
        check("10M segments", [round(x[2], 6) for x in segment_ipc(r)] == [0.5, 0.5, 0.5])
        check("a window counted from the start of the run", abs(ipc_window(r, 30, 50, from_start=True) - 0.5) < 1e-6)
        q = rates(r["stats"])
        check("demand MPKI from LOAD + RFO misses", abs(q["llc_demand_mpki"] - 305 / 30000.001) < 1e-9)
        check("row-buffer hit rate", abs(q["dram_rq_row_hit_rate"] - 0.7) < 1e-12)
        faster = json.loads(json.dumps(r))
        faster["stats"]["cycles"] = 50000000
        faster["stats"]["ipc"] = 30000001 / 50000000
        faster["timeline"] = [[10000001, 20000000], [20000001, 35000000], [30000001, 50000000]]
        c = compare_rows({"t_1B": faster}, {"t_1B": r})["t_1B"]
        check("compare: whole-run speedup", abs(c["whole"] - 20.0) < 1e-9)
        check("compare: per-segment speedups", [round(v, 6) for _, _, v in c["segments"]] == [0.0, 33.333333, 33.333333])
        b = table[("calibration/y/builtin-lru", "t_1B")]
        check("unreadable stats and a missing log are reported", len(b["problems"]) == 2 and b["stats"] is None)
        mismatch = root / "baselines" / "z"
        (mismatch / "raw").mkdir(parents=True)
        (mismatch / "raw" / "u_1B.champsim.json").write_text(json.dumps(_fake_raw(10, 20)))
        (mismatch / "u_1B.json").write_text(json.dumps({"ipc": 0.4}))
        m = row_for(root, mismatch, "u_1B")
        check("a record whose IPC disagrees with its raw file is flagged", any("differs" in p for p in m["problems"]))
    print("selftest:", "PASS" if not failures else f"FAIL ({len(failures)})")
    return 1 if failures else 0


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    which = parser.add_mutually_exclusive_group(required=True)
    which.add_argument("--build", action="store_true", help="write the table from every run under $AFAR_RESULTS")
    which.add_argument("--show", metavar="DIR", help="print one run directory's rows (relative to $AFAR_RESULTS)")
    which.add_argument("--compare", nargs=2, metavar=("A", "B"),
                       help="A's speedup over B, per trace and per 10M segment (directories relative to $AFAR_RESULTS)")
    which.add_argument("--selftest", action="store_true")
    parser.add_argument("--segment", type=int, default=10, help="with --compare: segment size in millions (default 10)")
    parser.add_argument("--out", help="with --build: where to write (default $AFAR_RESULTS/analysis/" + TABLE_NAME + ")")
    parser.add_argument("--table", help="with --show or --compare: the table to read (default as --build writes it)")
    args = parser.parse_args()
    if args.selftest:
        return selftest()
    if args.build:
        build(results_dir(), table_path(args.out))
        return 0
    table = load_table(table_path(args.table))
    if args.compare:
        return compare(args.compare[0], args.compare[1], table, args.segment)
    return show(args.show, table)


if __name__ == "__main__":
    sys.exit(main())
