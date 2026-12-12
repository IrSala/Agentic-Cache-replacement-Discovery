"""Accuracy vs cost of exact W+S options (prefixes of real runs) against the 200M + 1B reference."""
import json, sys, math, itertools, statistics as st
D = json.load(open(sys.argv[1]))
T14 = ['GemsFDTD_109B','astar_163B','bzip2_183B','cactusADM_734B','gcc_13B','leslie3d_1116B','libquantum_1210B',
       'mcf_46B','milc_360B','omnetpp_340B','soplex_66B','sphinx3_2520B','xalancbmk_748B','zeusmp_600B']
POL = ["srrip", "drrip", "ship", "mockingjay"]
def ipc(r, a, b):
    p = r["points"]; return (p[str(b)][0] - p[str(a)][0]) / (p[str(b)][1] - p[str(a)][1])
# per-trace wall-time rates (s per M instructions), medians over the 200M+1B runs
cw = {t: st.median(D["200+1000"][p][t]["warmup_s"] / 200 for p in D["200+1000"]) for t in T14}
cs = {t: st.median(D["200+1000"][p][t]["sim_s"] / 1000 for p in D["200+1000"]) for t in T14}
def cost(W, S): return sum(W * cw[t] + S * cs[t] for t in T14) / 3600  # CPU-hours per policy, 14 traces
def speedups(L, W, S, pols):
    out = {}
    for p in pols:
        if p not in D[L]: continue
        out[p] = {t: ipc(D[L][p][t], W, W + S) / ipc(D[L]["lru"][t], W, W + S) for t in T14}
    return out
ref = speedups("200+1000", 200, 1000, POL)
gref = {p: math.exp(st.mean(math.log(v) for v in ref[p].values())) for p in POL}
print("reference 200M+1B geomean speedup over LRU: " + ", ".join(f"{p} {v:.4f}" for p, v in gref.items()))
rows = []
for L, W, Ss in (("10+10", 10, [10]), ("20+50", 20, [10, 20, 30, 50]), ("50+200", 50, [10, 20, 50, 100, 150, 200]),
                 ("200+1000", 200, [10, 20, 50, 100, 200, 500])):
    for S in Ss:
        sp = speedups(L, W, S, POL); pols = [p for p in POL if p in sp]
        g = {p: math.exp(st.mean(math.log(v) for v in sp[p].values())) for p in pols}
        err = [100 * (g[p] / gref[p] - 1) for p in pols]
        gap = [100 * ((math.log(g[a]) - math.log(g[b])) - (math.log(gref[a]) - math.log(gref[b]))) for a, b in itertools.combinations(pols, 2)]
        order = sum((g[a] > g[b]) == (gref[a] > gref[b]) for a, b in itertools.combinations(pols, 2))
        pt = [100 * abs(sp[p][t] / ref[p][t] - 1) for p in pols for t in T14]
        rows.append((W, S, cost(W, S), err, gap, order, len(gap), st.mean(pt), dict(zip(pols, err))))
print(f"\n{'W+S':>9s} {'CPU-h':>6s} {'mean |err|':>10s} {'max |err|':>9s} {'gap RMS':>8s} {'order':>6s} {'per-trace |err|':>15s}  per-policy error (%)")
for W, S, c, err, gap, order, n, pt, pe in rows:
    print(f"{W:>4d}+{S:<4d} {c:6.1f} {st.mean(map(abs, err)):10.2f} {max(map(abs, err)):9.2f} {math.sqrt(st.mean(x*x for x in gap)):8.2f} {order:>3d}/{n:<2d} {pt:15.2f}  "
          + " ".join(f"{p[:4]} {v:+.2f}" for p, v in pe.items()))
print("\n(200+S rows are prefixes of the reference run itself, so they share its page placement and history.)")
