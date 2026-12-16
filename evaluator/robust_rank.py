"""Robust rankings (E9, S1): re-rank a campaign's behaviors under fitness versions that one trace can't carry.

    python -m evaluator.robust_rank [--campaign ID] [--table P] [--json P]   report (seconds)
    python -m evaluator.robust_rank --selftest

Reads the run-stats table (python -m evaluator.run_stats --build). Nothing is simulated, and no
campaign's fitness changes: this asks what a different fitness would have selected.

A behavior is a set of candidates with identical cycles on all 14 traces; it is named by its
earliest candidate. Each behavior's per-trace gain over the campaign's seed is in log points,
g_t = 100 * ln(IPC_candidate / IPC_seed). Today's fitness, the 14-trace geomean speedup over LRU,
ranks behaviors exactly as the mean of g_t does. The versions:

  mean          today's ranking: the mean of g_t
  drop best     the mean after dropping each behavior's largest g_t (E9)
  trimmed       the mean after dropping its largest and its smallest g_t
  median        the median g_t
  losses x2     the mean, with each loss counted twice
  traces up     S1: how many traces gain more than 0.1 log points, ties broken by the mean
  weighted      the mean weighted by 1 / s_t^2, where s_t is the trace's placement spread for
                Mockingjay (evaluator.score_noise): gains where layout moves the seed most count least

For each version the report gives how many behaviors beat the seed, its top five, and its rank
agreement (Kendall tau) with today's ranking. mj1's five finalists (job 164531) all scored below
Mockingjay at 50M + 200M, so a version that keeps them above the seed repeats today's mistake.
"""

import argparse
import json
import math
import statistics
import sys
from pathlib import Path

from evaluator import run_stats
from evaluator import score_noise

EVAL = score_noise.EVAL
TRACES = score_noise.TRACES
UP_THRESHOLD = 0.1          # log points


def behaviors(table, campaign, seed_dir, traces=TRACES):
    """(seed IPCs, [{"id", "generation", "candidates", "ipc": {trace: ipc}}]) for a campaign's
    candidates completed on every trace, grouped by identical cycles."""
    by_dir = {}
    for (d, t), row in table.items():
        if d.startswith(EVAL + "/") and t in traces:
            by_dir.setdefault(d, {})[t] = row
    seed = {t: by_dir.get(seed_dir, {}).get(t, {}).get("stats", {}).get("ipc") for t in traces}
    if not all(seed.values()):
        raise SystemExit(f"robust_rank: the seed's runs ({seed_dir}) aren't all in the table")
    groups = {}
    for d, rows in sorted(by_dir.items()):
        if len(rows) < len(traces):
            continue
        recs = [rows[t].get("record") or {} for t in traces]
        if any(r.get("campaign_id") != campaign or r.get("status") != "completed" for r in recs):
            continue
        if any(not rows[t].get("stats") for t in traces):
            continue
        key = tuple(rows[t]["stats"]["cycles"] for t in traces)
        gen = recs[0].get("generation")
        cid = d.rsplit("/", 1)[1]
        g = groups.setdefault(key, {"candidates": [], "ipc": {t: rows[t]["stats"]["ipc"] for t in traces}})
        g["candidates"].append((gen if gen is not None else -1, cid))
    out = []
    for g in groups.values():
        g["candidates"].sort()
        out.append({"id": g["candidates"][0][1], "generation": g["candidates"][0][0],
                    "candidates": len(g["candidates"]), "ipc": g["ipc"]})
    return seed, out


def gains(beh, seed, traces=TRACES):
    return [100 * math.log(beh["ipc"][t] / seed[t]) for t in traces]


def versions(weights=None):
    """name -> function(gains) -> score (higher is better)."""
    def drop_best(g):
        return statistics.mean(sorted(g)[:-1])

    def trimmed(g):
        return statistics.mean(sorted(g)[1:-1])

    def losses_x2(g):
        return statistics.mean([x if x >= 0 else 2 * x for x in g])

    def traces_up(g):
        return sum(x > UP_THRESHOLD for x in g) + statistics.mean(g) / 1000   # the mean breaks ties

    out = {"mean": statistics.mean, "drop best": drop_best, "trimmed": trimmed, "median": statistics.median,
           "losses x2": losses_x2, "traces up": traces_up}
    if weights:
        total = sum(weights)
        out["weighted"] = lambda g: sum(w * x for w, x in zip(weights, g)) / total
    return out


def kendall_tau(a, b):
    """Kendall's tau-b between two equal-length score lists."""
    n, conc, disc, ta, tb = len(a), 0, 0, 0, 0
    for i in range(n):
        for j in range(i + 1, n):
            da, db = a[i] - a[j], b[i] - b[j]
            if da == 0 and db == 0:
                continue
            if da == 0:
                ta += 1
            elif db == 0:
                tb += 1
            elif (da > 0) == (db > 0):
                conc += 1
            else:
                disc += 1
    denom = math.sqrt((conc + disc + ta) * (conc + disc + tb))
    return (conc - disc) / denom if denom else None


def placement_weights(table, traces=TRACES):
    """1 / s_t^2 from Mockingjay's placement spread per trace (score_noise), or None if not all seeds ran."""
    out = score_noise.analyze(table, traces, ("mockingjay",))
    spreads = [out["traces"][t]["mockingjay"]["placement"] for t in traces]
    if any(s is None for s in spreads):
        return None
    return [1 / max(s, 0.1) ** 2 for s in spreads]


def analyze(table, campaign="crc2-evolve-mj1", seed_dir=f"{EVAL}/{score_noise.SEED_MJ}",
            finalists=score_noise.FINALISTS, traces=TRACES, weights=None):
    seed, behs = behaviors(table, campaign, seed_dir, traces)
    behs = [b for b in behs if b["id"] != seed_dir.rsplit("/", 1)[1]]
    vers = versions(weights)
    names = list(vers)
    for b in behs:
        g = gains(b, seed, traces)
        b["gains"] = dict(zip(traces, g))
        b["scores"] = {n: f(g) for n, f in vers.items()}
    base = [b["scores"]["mean"] for b in behs]
    finalist_ids = set(finalists)
    result = {"behaviors": len(behs), "versions": {}}
    for n in names:
        ranked = sorted(behs, key=lambda b: -b["scores"][n])
        zero = 0 if n != "traces up" else None          # the seed's own score
        above = sum(b["scores"][n] > 0 for b in behs) if zero is not None else None
        top = [{"id": b["id"], "generation": b["generation"], "score": b["scores"][n], "mean": b["scores"]["mean"],
                "traces_up": sum(x > UP_THRESHOLD for x in b["gains"].values()),
                "best_trace": max(b["gains"], key=b["gains"].get)} for b in ranked[:5]]
        fin = {finalists.get(b["id"], b["id"]): {"rank": i + 1, "score": b["scores"][n]}
               for i, b in enumerate(ranked) if b["id"] in finalist_ids}
        result["versions"][n] = {"above_seed": above, "top": top, "finalists": fin,
                                 "tau_vs_mean": kendall_tau(base, [b["scores"][n] for b in behs])}
    result["finalist_gains"] = {finalists[b["id"]]: b["gains"] for b in behs if b["id"] in finalist_ids}
    return result


def fmt(v, digits=3):
    return "-" if v is None else f"{v:+.{digits}f}"


def report(out):
    print(f"{out['behaviors']} behaviors besides the seed. Scores in log points over the seed "
          f"('traces up' counts traces gaining > {UP_THRESHOLD}).\n")
    print(f"{'version':11s} {'above seed':>10s} {'tau vs mean':>11s}  top five (id gen: score, mean, traces up, best trace)")
    for n, v in out["versions"].items():
        tops = "; ".join(f"{t['id'][:8]} g{t['generation']}: {fmt(t['score'])}, {fmt(t['mean'])}, "
                         f"{t['traces_up']}, {t['best_trace'].split('_')[0]}" for t in v["top"][:3])
        above = "-" if v["above_seed"] is None else str(v["above_seed"])
        print(f"{n:11s} {above:>10s} {fmt(v['tau_vs_mean']):>11s}  {tops}")
    print("\nmj1's finalists (all below Mockingjay at 50M + 200M): rank and score under each version")
    names = list(next(iter(out["versions"].values()))["finalists"])
    print(f"{'version':11s} " + " ".join(f"{n:>15s}" for n in names))
    for n, v in out["versions"].items():
        print(f"{n:11s} " + " ".join(f"{v['finalists'][f]['rank']:>5d} {fmt(v['finalists'][f]['score']):>9s}"
                                     for f in names))


# --- selftest ---------------------------------------------------------------------

def selftest():
    failures = []

    def check(name, ok):
        print(f"  {'ok  ' if ok else 'FAIL'} {name}")
        if not ok:
            failures.append(name)

    traces = ("a_1B", "b_1B", "c_1B", "d_1B")
    seed_dir = f"{EVAL}/seed"
    table = {}

    def add(cid, ipcs, gen, campaign="camp"):
        for t, ipc in zip(traces, ipcs):
            table[(f"{EVAL}/{cid}", t)] = {"stats": {"ipc": ipc, "cycles": int(1e6 / ipc)},
                                            "record": {"campaign_id": campaign, "status": "completed", "generation": gen}}
    add("seed", [1.0, 1.0, 1.0, 1.0], 0)
    add("spiky", [1.10, 0.99, 0.99, 0.99], 3)      # one big gain, small losses
    add("broad", [1.01, 1.01, 1.01, 1.00], 5)      # small gains on three traces
    add("broad2", [1.01, 1.01, 1.01, 1.00], 2)     # the same behavior, earlier
    add("other", [1.5, 1.5, 1.5, 1.5], 1, campaign="elsewhere")
    seed, behs = behaviors(table, "camp", seed_dir, traces)
    check("groups identical cycles under the earliest candidate",
          sorted(b["id"] for b in behs) == ["broad2", "seed", "spiky"])
    check("other campaigns are left out", all(b["id"] != "other" for b in behs))
    out = analyze(table, "camp", seed_dir, {"spiky": "S", "broad2": "B"}, traces)
    v = out["versions"]
    check("today's mean prefers the spiky behavior", v["mean"]["top"][0]["id"] == "spiky")
    check("drop best prefers the broad one", v["drop best"]["top"][0]["id"] == "broad2")
    check("traces up prefers the broad one", v["traces up"]["top"][0]["id"] == "broad2")
    check("above-seed counts", v["mean"]["above_seed"] == 2 and v["drop best"]["above_seed"] == 1)
    check("finalists are ranked", v["mean"]["finalists"]["S"]["rank"] == 1 and v["mean"]["finalists"]["B"]["rank"] == 2)
    check("kendall tau of a ranking with itself", abs(kendall_tau([1, 2, 3], [1, 2, 3]) - 1) < 1e-12
          and abs(kendall_tau([1, 2, 3], [3, 2, 1]) + 1) < 1e-12)
    w = analyze(table, "camp", seed_dir, {}, traces, weights=[0.01, 1, 1, 1])
    check("weighting down the spiky trace flips the order", w["versions"]["weighted"]["top"][0]["id"] == "broad2")
    print("selftest:", "PASS" if not failures else f"FAIL ({len(failures)})")
    return 1 if failures else 0


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--campaign", default="crc2-evolve-mj1")
    parser.add_argument("--table", help="the run-stats table (default $AFAR_RESULTS/analysis/" + run_stats.TABLE_NAME + ")")
    parser.add_argument("--json", help="also write the numbers to this file")
    parser.add_argument("--selftest", action="store_true")
    args = parser.parse_args()
    if args.selftest:
        return selftest()
    table = run_stats.load_table(run_stats.table_path(args.table))
    out = analyze(table, args.campaign, weights=placement_weights(table))
    report(out)
    if args.json:
        Path(args.json).write_text(json.dumps(out, indent=2) + "\n")
        print(f"\nwrote {args.json}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
