"""Score noise: how far each known source of error moves a policy's per-trace speedup over LRU.

    python -m evaluator.score_noise [--table P] [--json P]   report from the run-stats table (seconds)
    python -m evaluator.score_noise --selftest

Every number comes from runs that already exist, read from the run-stats table
(python -m evaluator.run_stats --build). Nothing is simulated.

The search scores a candidate by its per-trace speedup over LRU at 20M warmup + 50M simulated
instructions under placement seed 1. Each source below changes that speedup, measured the same
way for each policy, in log points: 100 * ln(IPC_policy / IPC_LRU), with LRU from the same runs.
A log point is about a percent for small changes, and a difference of log points is relative: a
window error of +2 means the shorter run overstates the speedup ratio by about 2%, whatever its
size. (The report's "search" column alone is the plain percent speedup, for orientation.)

  window      the search length against the whole trace (200M + 1B), and the validation length
              (50M + 200M) against the whole trace. Signed: positive means the shorter run
              overstates the speedup (docs/trace-calibration.md section 5)
  history 50  the same trace instructions, 50M-70M, after 20M of warmup (the search's run) and
              after 50M (the validation run's first 20M simulated). Signed: the first minus the second
  history 1B  the same trace instructions, 50M-70M, after 20M of warmup and after about 1B
              instructions of history (the 200M + 1B run's second pass over the trace, run
              positions 1050M-1070M). Signed the same way
  placement   max - min over placement seeds 1-4 at the search length (E3, docs/layout-study.md)
  pairs       the same spread for one policy's IPC against another's under the same seed: does
              layout luck cancel when two policies are compared directly?

For scale, the report puts beside them the gain over its seed that mj1's best candidate (g15,
c1e19ac19bf9b4fa) showed at the search length, and against Mockingjay at 50M + 200M.

The errors above are on speedup over LRU. Selection compares a candidate with its parent, and part
of each error is shared between them. So the report ends with the one direct measure of that
difference: for the mj1 candidates run at both lengths (the five finalists of job 164531, and the
two broad behaviors of job 185505), each one's per-trace gain over Mockingjay at the
search length minus its gain at 50M + 200M (finalists, in log points).

Once mj1 candidates have run under placement seeds 2-4 (directories named by candidate id in
calibration/crc2-layout-s<n>-v1/, as Mockingjay's are), the report adds the matching measure for
placement (variants): each candidate's per-trace gain over Mockingjay under each seed, and its
spread. If a variant's spread is well below Mockingjay's own against LRU, layout luck is shared
between them and largely cancels when candidates are compared; if not, each score needs several seeds.
"""

import argparse
import itertools
import json
import math
import statistics
import sys
from pathlib import Path

from evaluator import run_stats

TRACES = ("GemsFDTD_109B", "astar_163B", "bzip2_183B", "cactusADM_734B", "gcc_13B", "leslie3d_1116B",
          "libquantum_1210B", "mcf_46B", "milc_360B", "omnetpp_340B", "soplex_66B", "sphinx3_2520B",
          "xalancbmk_748B", "zeusmp_600B")                       # crc2-evolve-v1's 14
BUILTINS = ("srrip", "drrip", "ship")
POLICIES = BUILTINS + ("mockingjay",)
SEED_MJ = "89b4e98155c5361e"          # seeds/mockingjay.h, the mj1 seed, as evaluated at the search length
FIXED_MJ = "378e4f2e6345ad14"         # ports/mockingjay/mockingjay-fixed.h: the same code, run at longer lengths
G15 = "c1e19ac19bf9b4fa"              # mj1's best candidate (docs/status.md)
FINALISTS = {"c1e19ac19bf9b4fa": "g15", "3e5c1fc917a5834e": "g7", "e3493cf62daf2240": "g19",
             "1d815feb0b1bfa74": "g11", "7655679b27cfd375": "g24"}   # job 164531, at 50M + 200M
VALIDATED = {**FINALISTS, "3705d43bf4e28d28": "3705d43b", "041c5a4fd8196bdc": "041c5a4f"}   # and job 185505
EVAL = "evaluations/crc2-evolve-v1/champsim_ipc"


def dirs_at(length, seed=1):
    """policy -> run directory (relative to $AFAR_RESULTS), LRU included."""
    if length == "20+50":
        if seed == 1:
            d = {p: f"calibration/crc2-cal-L2-v1/builtin-{p}" for p in ("lru",) + BUILTINS}
            d["mockingjay"] = f"{EVAL}/{SEED_MJ}"
            return d
        d = {p: f"calibration/crc2-layout-s{seed}-v1/builtin-{p}" for p in ("lru",) + BUILTINS}
        d["mockingjay"] = f"calibration/crc2-layout-s{seed}-v1/{SEED_MJ}"
        return d
    if length == "50+200":
        d = {p: f"calibration/crc2-cal-ref-v1/builtin-{p}" for p in ("lru",) + BUILTINS}
        d["mockingjay"] = f"calibration/crc2-validate-v1/{FIXED_MJ}"
        return d
    if length == "200+1000":
        d = {p: f"calibration/crc2-final-v1/builtin-{p}" for p in BUILTINS}
        d["lru"] = "baselines/crc2-final-v1"
        d["mockingjay"] = f"calibration/crc2-final-v1/{FIXED_MJ}"
        return d
    raise ValueError(length)


SEEDS = (1, 2, 3, 4)
HISTORY_WINDOW = (50, 70)              # trace instructions, millions
WRAP_M = 1000                          # the 200M + 1B run's second pass starts at run position 1000M


def pct(a, b):
    return 100 * (a / b - 1) if a and b else None


def lp(a, b):
    """Log points: 100 * ln(a / b)."""
    return 100 * math.log(a / b) if a and b else None


def to_pct(log_points):
    return 100 * (math.exp(log_points / 100) - 1) if log_points is not None else None


def speedup(table, rel_p, rel_lru, trace, window=None):
    """100 * ln(IPC_p / IPC_LRU) over the whole run, or over (a, b) counted from the start of the run."""
    rp, rl = table.get((rel_p, trace)), table.get((rel_lru, trace))
    if not (rp and rl and rp["stats"] and rl["stats"]):
        return None
    if window is None:
        return lp(rp["stats"]["ipc"], rl["stats"]["ipc"])
    a, b = window
    return lp(run_stats.ipc_window(rp, a, b, from_start=True), run_stats.ipc_window(rl, a, b, from_start=True))


def ipc_of(table, rel, trace):
    r = table.get((rel, trace))
    return r["stats"]["ipc"] if r and r["stats"] else None


def diff(a, b):
    return a - b if a is not None and b is not None else None


def spread(values):
    values = [v for v in values if v is not None]
    return max(values) - min(values) if len(values) >= 2 else None


def mean_or_none(values):
    """The suite's geomean, in log points, is the mean of the traces' log points."""
    values = [v for v in values if v is not None]
    return statistics.mean(values) if values else None


def mean_abs(values):
    values = [abs(v) for v in values if v is not None]
    return statistics.mean(values) if values else None


def analyze(table, traces=TRACES, policies=POLICIES):
    s20 = {seed: dirs_at("20+50", seed) for seed in SEEDS}
    s50, sref = dirs_at("50+200"), dirs_at("200+1000")
    a, b = HISTORY_WINDOW
    per = {}
    for t in traces:
        row = {}
        for p in policies:
            at = {seed: speedup(table, s20[seed][p], s20[seed]["lru"], t) for seed in SEEDS}
            val = speedup(table, s50[p], s50["lru"], t)
            ref = speedup(table, sref[p], sref["lru"], t)
            short = speedup(table, s20[1][p], s20[1]["lru"], t, (a, b))
            row[p] = {
                "search": at[1], "search_pct": to_pct(at[1]), "validation": val, "whole_trace": ref,
                "window_search": diff(at[1], ref), "window_validation": diff(val, ref),
                "history_50": diff(short, speedup(table, s50[p], s50["lru"], t, (a, b))),
                "history_1B": diff(short, speedup(table, sref[p], sref["lru"], t, (WRAP_M + a, WRAP_M + b))),
                "placement": spread(at.values()),
                "by_seed": at,
            }
        lru = {seed: ipc_of(table, s20[seed]["lru"], t) for seed in SEEDS}
        row["lru_placement"] = spread(lp(v, statistics.mean([x for x in lru.values() if x])) for v in lru.values()
                                      if v) if any(lru.values()) else None
        row["pairs"] = {}
        for p, q in itertools.combinations(policies, 2):
            row["pairs"][f"{p}/{q}"] = spread(lp(ipc_of(table, s20[seed][p], t), ipc_of(table, s20[seed][q], t))
                                               for seed in SEEDS)
        row["g15"] = {"search": pct(ipc_of(table, f"{EVAL}/{G15}", t), ipc_of(table, f"{EVAL}/{SEED_MJ}", t)),
                      "validation": pct(ipc_of(table, f"calibration/crc2-validate-v1/{G15}", t),
                                        ipc_of(table, f"calibration/crc2-validate-v1/{FIXED_MJ}", t))}
        per[t] = row

    suite = {}
    for p in policies:
        g = {k: mean_or_none([per[t][p][k] for t in traces]) for k in ("search", "validation", "whole_trace")}
        by_seed = {seed: mean_or_none([per[t][p]["by_seed"][seed] for t in traces]) for seed in SEEDS}
        suite[p] = {**g, **{f"{k}_pct": to_pct(g[k]) for k in g}, "window_search": diff(g["search"], g["whole_trace"]),
                    "window_validation": diff(g["validation"], g["whole_trace"]),
                    "placement": spread(by_seed.values()), "by_seed": by_seed}
    g15 = {k: to_pct(mean_or_none([lp(1 + v / 100, 1) if v is not None else None for v in
                                    (per[t]["g15"][k] for t in traces)])) for k in ("search", "validation")}

    summary = {}
    for p in policies:
        summary[p] = {k: mean_abs([per[t][p][k] for t in traces]) if k != "placement"
                      else statistics.mean([per[t][p][k] for t in traces if per[t][p][k] is not None])
                      for k in ("window_search", "window_validation", "history_50", "history_1B", "placement")}
    pairs = {k: statistics.mean([per[t]["pairs"][k] for t in traces if per[t]["pairs"][k] is not None])
             for k in per[traces[0]]["pairs"]}
    finalists = {}
    for cid, name in VALIDATED.items():
        rows = {}
        for t in traces:
            short = lp(ipc_of(table, f"{EVAL}/{cid}", t), ipc_of(table, f"{EVAL}/{SEED_MJ}", t))
            long_ = lp(ipc_of(table, f"calibration/crc2-validate-v1/{cid}", t),
                       ipc_of(table, f"calibration/crc2-validate-v1/{FIXED_MJ}", t))
            rows[t] = {"search": short, "validation": long_, "change": diff(short, long_)}
        if any(r["change"] is not None for r in rows.values()):
            finalists[name] = {"traces": rows, "mean_abs_change": mean_abs([r["change"] for r in rows.values()]),
                               "suite_search": mean_or_none([r["search"] for r in rows.values()]),
                               "suite_validation": mean_or_none([r["validation"] for r in rows.values()])}
    variants = {}
    layout_dirs = {seed: f"calibration/crc2-layout-s{seed}-v1/" for seed in SEEDS if seed != 1}
    found = {d[len(prefix):] for (d, _) in table for prefix in layout_dirs.values() if d.startswith(prefix)}
    for cid in sorted(c for c in found if "/" not in c and not c.startswith("builtin-") and c != SEED_MJ):
        rel = {1: f"{EVAL}/{cid}", **{seed: f"{pre}{cid}" for seed, pre in layout_dirs.items()}}
        rows = {}
        for t in traces:
            by_seed = {seed: lp(ipc_of(table, rel[seed], t), ipc_of(table, s20[seed]["mockingjay"], t)) for seed in SEEDS}
            rows[t] = {"by_seed": by_seed, "spread": spread(by_seed.values())}
        suite_by_seed = {seed: mean_or_none([rows[t]["by_seed"][seed] for t in traces])
                         if all(rows[t]["by_seed"][seed] is not None for t in traces) else None for seed in SEEDS}
        spreads = [rows[t]["spread"] for t in traces if rows[t]["spread"] is not None]
        variants[cid] = {"name": FINALISTS.get(cid, cid[:8]), "traces": rows, "suite_by_seed": suite_by_seed,
                         "mean_spread": statistics.mean(spreads) if spreads else None,
                         "seeds_complete": [seed for seed, v in suite_by_seed.items() if v is not None],
                         "suite_sd": sd_or_none(suite_by_seed.values()),
                         "other_seeds_mean": mean_or_none([v for seed, v in suite_by_seed.items() if seed != 1])}
    variant_noise = variant_noise_of(variants, suite)
    missing = sorted({f"{t} {p} {k}" for t in traces for p in policies
                      for k in ("search", "validation", "whole_trace", "window_search", "history_50",
                                "history_1B", "placement") if per[t][p][k] is None})
    return {"traces": per, "suite": suite, "g15": g15, "summary": summary, "pairs": pairs,
            "finalists": finalists, "variants": variants,
            "variant_noise": variant_noise, "missing": missing}


def sd_or_none(values):
    values = list(values)
    return statistics.stdev(values) if len(values) > 1 and None not in values else None


def variant_noise_of(variants, suite):
    """How far one placement seed moves a suite score: the standard deviation over seeds of Mockingjay's
    speedup over LRU, of a candidate's gain over Mockingjay, and of the difference between two candidates
    (the last two pooled: the root of the mean variance)."""
    done = {cid: v["suite_by_seed"] for cid, v in variants.items() if v["suite_sd"] is not None}
    if not done:
        return None
    pairs = {f"{variants[a]['name']}/{variants[b]['name']}": sd_or_none([done[a][k] - done[b][k] for k in SEEDS])
             for a, b in itertools.combinations(done, 2)}

    def pooled(sds):
        return math.sqrt(statistics.mean(x * x for x in sds)) if sds else None

    return {"mockingjay_vs_lru_sd": sd_or_none(suite["mockingjay"]["by_seed"].values()),
            "gain_sd": pooled([variants[cid]["suite_sd"] for cid in done]),
            "pair_sd": pooled(list(pairs.values())), "pairs": pairs}


def fmt(v, width=7, digits=2, sign=True):
    if v is None:
        return f"{'-':>{width}s}"
    return f"{v:+{width}.{digits}f}" if sign else f"{v:{width}.{digits}f}"


def report(out):
    per = out["traces"]
    print("Per-trace speedup over LRU. 'search' is in percent; the error columns are in log points")
    print("(100 x ln of the ratio, about a percent of the speedup ratio). Window and history are signed;")
    print("placement is max - min over seeds 1-4. g15 is mj1's best candidate against its seed, in percent.\n")
    for p in ("mockingjay",) + BUILTINS:
        print(f"{p}:")
        print(f"  {'trace':17s} {'search':>7s} {'window':>7s} {'win val':>7s} {'hist50':>7s} {'hist1B':>7s} "
              f"{'place':>7s}" + ("   g15 search  g15 valid" if p == "mockingjay" else ""))
        for t, row in per.items():
            r = row[p]
            line = (f"  {t:17s} {fmt(r['search_pct'])} {fmt(r['window_search'])} {fmt(r['window_validation'])} "
                    f"{fmt(r['history_50'])} {fmt(r['history_1B'])} {fmt(r['placement'], sign=False)}")
            if p == "mockingjay":
                line += f"   {fmt(row['g15']['search'], 10)} {fmt(row['g15']['validation'], 10)}"
            print(line)
        s = out["summary"][p]
        print(f"  {'mean |.|':17s} {'':7s} {fmt(s['window_search'], sign=False)} {fmt(s['window_validation'], sign=False)} "
              f"{fmt(s['history_50'], sign=False)} {fmt(s['history_1B'], sign=False)} {fmt(s['placement'], sign=False)}\n")

    print("Suite (14-trace geomean speedup over LRU, in percent; errors in log points):")
    print(f"  {'policy':11s} {'search':>7s} {'valid':>7s} {'whole':>7s} {'window':>7s} {'win val':>7s} {'place':>7s}")
    for p, s in out["suite"].items():
        print(f"  {p:11s} {fmt(s['search_pct'])} {fmt(s['validation_pct'])} {fmt(s['whole_trace_pct'])} "
              f"{fmt(s['window_search'])} {fmt(s['window_validation'])} {fmt(s['placement'], sign=False)}")
    print(f"  g15 against its seed: {fmt(out['g15']['search'], 6, 3)} at the search length, "
          f"{fmt(out['g15']['validation'], 6, 3)} at 50M + 200M\n")

    print("Placement spread of one policy against another under the same seed (mean over traces):")
    own = {p: out["summary"][p]["placement"] for p in POLICIES}
    for k, v in sorted(out["pairs"].items(), key=lambda kv: kv[1]):
        p, q = k.split("/")
        print(f"  {k:22s} {v:5.2f}   (each against LRU: {own[p]:.2f}, {own[q]:.2f})")
    if out["finalists"]:
        names = list(out["finalists"])
        print("\nmj1 candidates against Mockingjay, log points: gain at the search length minus gain at 50M + 200M")
        print(f"  {'trace':17s} " + " ".join(f"{n[:7]:>7s}" for n in names))
        for t in per:
            print(f"  {t:17s} " + " ".join(fmt(out['finalists'][n]['traces'][t]['change']) for n in names))
        print(f"  {'mean |.|':17s} " + " ".join(fmt(out['finalists'][n]['mean_abs_change'], sign=False) for n in names))
        print(f"  {'suite, search':17s} " + " ".join(fmt(out['finalists'][n]['suite_search'], digits=3) for n in names))
        print(f"  {'suite, 50M+200M':17s} " + " ".join(fmt(out['finalists'][n]['suite_validation'], digits=3)
                                                    for n in names))
    if out["variants"]:
        mj_own = out["summary"]["mockingjay"]["placement"]
        print(f"\nmj1 candidates under placement seeds: gain over Mockingjay by seed, log points "
              f"(Mockingjay's own spread against LRU averages {mj_own:.2f})")
        for cid, v in out["variants"].items():
            seeds = " ".join(f"s{k} {fmt(x, 6, 3)}" for k, x in v["suite_by_seed"].items())
            print(f"  {v['name']:9s} suite: {seeds}   mean of s2-s4 {fmt(v['other_seeds_mean'], 6, 3)}   "
                  f"sd {fmt(v['suite_sd'], 5, 3, sign=False)}   mean per-trace spread {fmt(v['mean_spread'], 5, sign=False)}")
            worst = sorted(((r["spread"], t) for t, r in v["traces"].items() if r["spread"] is not None), reverse=True)[:3]
            for sp, t in worst:
                by = " ".join(fmt(x, 6) for x in v["traces"][t]["by_seed"].values())
                print(f"  {'':9s}   {t:17s} spread {sp:5.2f}: {by}")
        vn = out["variant_noise"]
        if vn:
            print(f"  One seed moves the suite score by (standard deviation): Mockingjay against LRU "
                  f"{fmt(vn['mockingjay_vs_lru_sd'], 5, 3, sign=False)}, a candidate against Mockingjay "
                  f"{fmt(vn['gain_sd'], 5, 3, sign=False)}, two candidates {fmt(vn['pair_sd'], 5, 3, sign=False)}")
    if out["missing"]:
        print(f"\nmissing ({len(out['missing'])}): " + ", ".join(out["missing"][:12]))


# --- selftest ---------------------------------------------------------------------

def _row(ipc, warm=20, sim=50):
    """A synthetic run-stats row at a constant IPC."""
    step = 10
    timeline = [[m * 10**6, int(m * 10**6 / ipc)] for m in range(step, sim + 1, step)]
    return {"stats": {"ipc": ipc, "instructions": sim * 10**6, "cycles": int(sim * 10**6 / ipc)},
            "warmup": [warm * 10**6, warm * 10**6], "timeline": timeline}


def selftest():
    failures = []

    def check(name, ok):
        print(f"  {'ok  ' if ok else 'FAIL'} {name}")
        if not ok:
            failures.append(name)

    traces = ("a_1B", "b_1B")
    table = {}
    lengths = {"20+50": (20, 50), "50+200": (50, 200), "200+1000": (200, 1000 + 200)}
    for t in traces:
        for seed in SEEDS:
            for p, rel in dirs_at("20+50", seed).items():
                # LRU at 1.0 everywhere; each policy 10% faster under seed 1, 10% + seed% under others
                ipc = 1.0 if p == "lru" else 1.10 + (0.0 if seed == 1 else seed / 100)
                table[(rel, t)] = _row(ipc, *lengths["20+50"])
        for length in ("50+200", "200+1000"):
            for p, rel in dirs_at(length).items():
                ipc = 1.0 if p == "lru" else (1.08 if length == "200+1000" else 1.09)
                warm, sim = lengths[length]
                table[(rel, t)] = _row(ipc, warm, sim)
        table[(f"{EVAL}/{G15}", t)] = _row(1.111)
    for t in traces:
        table[(f"{EVAL}/v1", t)] = _row(1.10 * 1.01)
        for seed in SEEDS[1:]:
            table[(f"calibration/crc2-layout-s{seed}-v1/v1", t)] = _row((1.10 + seed / 100) * 1.01)
    out = analyze(table, traces)
    v = out["variants"].get("v1")
    check("variants: found under every seed", v is not None and v["seeds_complete"] == list(SEEDS))
    check("variants: a gain over Mockingjay that layout doesn't move has no spread",
          v is not None and v["mean_spread"] < 1e-9 and abs(v["suite_by_seed"][3] - 100 * math.log(1.01)) < 1e-9)
    check("variants: mean over the seeds the search didn't use",
          v is not None and abs(v["other_seeds_mean"] - 100 * math.log(1.01)) < 1e-9 and v["suite_sd"] < 1e-9)
    fake = {c: {"name": c, "suite_by_seed": dict(zip(SEEDS, g)), "suite_sd": sd_or_none(g)}
            for c, g in (("a", (1.0, 2.0, 3.0, 4.0)), ("b", (0.0, 1.0, 2.0, 3.0)))}
    vn = variant_noise_of(fake, {"mockingjay": {"by_seed": dict(zip(SEEDS, (0.0, 2.0, 4.0, 6.0)))}})
    sd = math.sqrt(5 / 3)                                  # of 1, 2, 3, 4
    check("variant noise: shared luck cancels between candidates",
          abs(vn["gain_sd"] - sd) < 1e-9 and vn["pair_sd"] < 1e-9 and abs(vn["mockingjay_vs_lru_sd"] - 2 * sd) < 1e-9)
    r = out["traces"]["a_1B"]["ship"]
    L = lambda x: 100 * math.log(x)
    check("search-length speedup, in percent and in log points",
          abs(r["search_pct"] - 10.0) < 1e-9 and abs(r["search"] - L(1.10)) < 1e-9)
    check("window: search against whole trace", abs(r["window_search"] - (L(1.10) - L(1.08))) < 1e-9)
    check("window: validation against whole trace", abs(r["window_validation"] - (L(1.09) - L(1.08))) < 1e-9)
    check("history 50: same window after 20M and 50M of warmup", abs(r["history_50"] - (L(1.10) - L(1.09))) < 1e-4)
    check("history 1B: the long run's second pass", abs(r["history_1B"] - (L(1.10) - L(1.08))) < 1e-4)
    check("placement: max - min over seeds", abs(r["placement"] - (L(1.14) - L(1.10))) < 1e-9)
    check("pairs: identical policies cancel", out["traces"]["a_1B"]["pairs"]["srrip/ship"] == 0.0)
    check("g15 against the seed", abs(out["traces"]["a_1B"]["g15"]["search"] - 1.0) < 1e-6)
    check("suite geomean", abs(out["suite"]["ship"]["search_pct"] - 10.0) < 1e-9)
    check("nothing missing", out["missing"] == [])
    del table[(dirs_at("200+1000")["lru"], "b_1B")]
    check("a missing run is reported", any(m.startswith("b_1B") for m in analyze(table, traces)["missing"]))
    print("selftest:", "PASS" if not failures else f"FAIL ({len(failures)})")
    return 1 if failures else 0


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--table", help="the run-stats table (default $AFAR_RESULTS/analysis/" + run_stats.TABLE_NAME + ")")
    parser.add_argument("--json", help="also write the numbers to this file")
    parser.add_argument("--selftest", action="store_true")
    args = parser.parse_args()
    if args.selftest:
        return selftest()
    out = analyze(run_stats.load_table(run_stats.table_path(args.table)))
    report(out)
    if args.json:
        Path(args.json).write_text(json.dumps(out, indent=2) + "\n")
        print(f"\nwrote {args.json}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
