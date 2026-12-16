"""Do the run-stats table's extra counters explain IPC where demand MPKI doesn't?

1. Mockingjay on cactusADM under placement seeds 1-4: IPC, demand MPKI, LLC miss latency, DRAM row hits.
2. Across mj1's distinct behaviors, per trace: R^2 of d ln(IPC) against d ln(demand MPKI) alone, and
   with d ln(LLC miss latency) and d(writeback misses per KI) added (least squares, vs the seed).
3. The same, with the LLC's load misses and RFO misses as separate predictors (the record's demand
   MPKI adds them together).

Reads the run-stats table (python -m evaluator.run_stats --build). Run from the repository root:
    .venv/evaluator/bin/python scripts/analysis/load_misses.py
"""
import math
import os
import statistics as st
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from evaluator import run_stats, robust_rank, score_noise  # noqa: E402

table = run_stats.load_table(run_stats.table_path())
print("1. Mockingjay, cactusADM_734B, by placement seed")
print(f"  {'seed':4s} {'IPC':>6s} {'dMPKI':>6s} {'LLC lat':>7s} {'RQ row hit':>10s} {'wb MPKI':>7s} {'LRU IPC':>7s} {'LRU lat':>7s}")
for seed in score_noise.SEEDS:
    d = score_noise.dirs_at("20+50", seed)
    m, l = table[(d["mockingjay"], "cactusADM_734B")], table[(d["lru"], "cactusADM_734B")]
    q, ql = run_stats.rates(m["stats"]), run_stats.rates(l["stats"])
    print(f"  {seed:4d} {q['ipc']:6.3f} {q['llc_demand_mpki']:6.2f} {q['llc_miss_latency']:7.1f} "
          f"{q['dram_rq_row_hit_rate']:10.3f} {q['llc_writeback_mpki']:7.2f} {ql['ipc']:7.3f} {ql['llc_miss_latency']:7.1f}")


def ols_r2(y, xs):
    """R^2 of y on the columns xs (with intercept), by normal equations."""
    n, k = len(y), len(xs) + 1
    X = [[1.0] + [x[i] for x in xs] for i in range(n)]
    A = [[sum(X[r][i] * X[r][j] for r in range(n)) for j in range(k)] for i in range(k)]
    b = [sum(X[r][i] * y[r] for r in range(n)) for i in range(k)]
    # Gaussian elimination
    for c in range(k):
        p = max(range(c, k), key=lambda r: abs(A[r][c]))
        A[c], A[p], b[c], b[p] = A[p], A[c], b[p], b[c]
        if abs(A[c][c]) < 1e-15:
            return None
        for r in range(k):
            if r != c:
                f = A[r][c] / A[c][c]
                A[r] = [a - f * e for a, e in zip(A[r], A[c])]
                b[r] -= f * b[c]
    beta = [b[i] / A[i][i] for i in range(k)]
    fit = [sum(beta[j] * X[r][j] for j in range(k)) for r in range(n)]
    my = st.mean(y)
    ss_tot = sum((v - my) ** 2 for v in y)
    return 1 - sum((v - f) ** 2 for v, f in zip(y, fit)) / ss_tot if ss_tot else None


seed_ipc, behs = robust_rank.behaviors(table, "crc2-evolve-mj1", f"{score_noise.EVAL}/{score_noise.SEED_MJ}")
E = score_noise.EVAL
print(f"\n2. {len(behs)} mj1 behaviors; per trace, R^2 of d ln IPC vs the seed")
print(f"  {'trace':17s} {'MPKI':>6s} {'+lat':>6s} {'+lat+wb':>8s} {'lat only':>8s}  sd(d ln IPC) %")
for t in score_noise.TRACES:
    sr = run_stats.rates(table[(f"{E}/{score_noise.SEED_MJ}", t)]["stats"])
    y, xm, xl, xw = [], [], [], []
    for b in behs:
        r = table[(f"{E}/{b['id']}", t)]
        q = run_stats.rates(r["stats"])
        if not (q["llc_demand_mpki"] and sr["llc_demand_mpki"] and q["llc_miss_latency"]):
            continue
        y.append(100 * math.log(q["ipc"] / sr["ipc"]))
        xm.append(math.log(q["llc_demand_mpki"] / sr["llc_demand_mpki"]))
        xl.append(math.log(q["llc_miss_latency"] / sr["llc_miss_latency"]))
        xw.append(q["llc_writeback_mpki"] - sr["llc_writeback_mpki"])
    r1, r2, r3, rl = ols_r2(y, [xm]), ols_r2(y, [xm, xl]), ols_r2(y, [xm, xl, xw]), ols_r2(y, [xl])
    f = lambda v: f"{v:6.3f}" if v is not None else "     -"
    print(f"  {t:17s} {f(r1)} {f(r2)} {f(r3):>8s} {f(rl):>8s}  {st.pstdev(y):.2f}")

print("\n3. Same behaviors: R^2 with load misses and RFO misses separated (the record lumps them)")
print(f"  {'trace':17s} {'demand':>7s} {'load':>7s} {'load,rfo':>8s} {'+lat,wb':>8s}")
for t in score_noise.TRACES:
    s0 = table[(f"{E}/{score_noise.SEED_MJ}", t)]["stats"]
    y, xd, xl, xr, xlat, xw = [], [], [], [], [], []
    for b in behs:
        s = table[(f"{E}/{b['id']}", t)]["stats"]
        if not (s["llc_load_miss"] and s0["llc_load_miss"] and s["llc_rfo_miss"] and s0["llc_rfo_miss"]):
            continue
        ki, k0 = s["instructions"], s0["instructions"]
        y.append(100 * math.log(s["ipc"] / s0["ipc"]))
        xd.append(math.log(((s["llc_load_miss"] + s["llc_rfo_miss"]) / ki) / ((s0["llc_load_miss"] + s0["llc_rfo_miss"]) / k0)))
        xl.append(math.log((s["llc_load_miss"] / ki) / (s0["llc_load_miss"] / k0)))
        xr.append(math.log((s["llc_rfo_miss"] / ki) / (s0["llc_rfo_miss"] / k0)))
        xlat.append(math.log(s["llc_miss_latency"] / s0["llc_miss_latency"]))
        xw.append(1000 * (s["llc_write_miss"] / ki - s0["llc_write_miss"] / k0))
    f = lambda v: f"{v:7.3f}" if v is not None else "      -"
    print(f"  {t:17s} {f(ols_r2(y, [xd]))} {f(ols_r2(y, [xl]))} {f(ols_r2(y, [xl, xr])):>8s} {f(ols_r2(y, [xl, xr, xlat, xw])):>8s}")
