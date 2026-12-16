"""Spread windows vs one contiguous window, inside the 200M + 1B runs (sampling error only: same run as the reference)."""
import json, sys, math, itertools, statistics as st
D = json.load(open(sys.argv[1])); F = D["200+1000"]
T14 = ['GemsFDTD_109B','astar_163B','bzip2_183B','cactusADM_734B','gcc_13B','leslie3d_1116B','libquantum_1210B',
       'mcf_46B','milc_360B','omnetpp_340B','soplex_66B','sphinx3_2520B','xalancbmk_748B','zeusmp_600B']
POL = ["srrip", "drrip", "ship", "mockingjay"]
cw = {t: st.median(F[p][t]["warmup_s"] / 200 for p in F) for t in T14}
cs = {t: st.median(F[p][t]["sim_s"] / 1000 for p in F) for t in T14}
def ipc(r, wins):
    p = r["points"]; i = sum(p[str(b)][0] - p[str(a)][0] for a, b in wins); c = sum(p[str(b)][1] - p[str(a)][1] for a, b in wins)
    return i / c
def score(wins):
    sp = {q: {t: ipc(F[q][t], wins) / ipc(F["lru"][t], wins) for t in T14} for q in POL}
    return sp, {q: math.exp(st.mean(math.log(v) for v in sp[q].values())) for q in POL}
ref_sp, ref = score([(200, 1200)])
def report(name, wins, warm, sim):
    sp, g = score(wins)
    err = [100 * (g[q] / ref[q] - 1) for q in POL]
    order = sum((g[a] > g[b]) == (ref[a] > ref[b]) for a, b in itertools.combinations(POL, 2))
    pt = st.mean(100 * abs(sp[q][t] / ref_sp[q][t] - 1) for q in POL for t in T14)
    cost = sum(warm * cw[t] + sim * cs[t] for t in T14) / 3600
    print(f"{name:34s} {cost:6.1f} {st.mean(map(abs, err)):6.2f} {max(map(abs, err)):6.2f} {order:3d}/6 {pt:6.2f}")
print(f"{'option (inside the 200M+1B runs)':34s} {'CPU-h':>6s} {'mean':>6s} {'max':>6s} {'order':>5s} {'trace':>6s}")
for S in (50, 100):
    report(f"contiguous {S}M after 200M", [(200, 200 + S)], 200, S)
for k, L in ((5, 10), (10, 10), (5, 20), (10, 20)):
    step = 1000 // k
    wins = [(200 + j * step, 200 + j * step + L) for j in range(k)]
    # one run: warm 200M, then alternate L simulated + (step-L) warmed, to the last window
    report(f"{k} windows of {L}M, every {step}M", wins, 200 + (k - 1) * (step - L), k * L)
