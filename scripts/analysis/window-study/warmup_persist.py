"""Do history/layout differences average out over longer stretches of one run?

Same trace instructions 60-200M: the 50M + 200M run against the 200M + 1B run's second pass
(run positions 1060-1200M). Split the 140M into blocks of L million instructions, score each block
in both runs, and take the relative difference. If differences were independent from block to
block, the mean |difference| would fall like 1/sqrt(L); if persistent, it stays flat."""
import json, sys, math, statistics as st
D = json.load(open(sys.argv[1]))
T14 = ['GemsFDTD_109B','astar_163B','bzip2_183B','cactusADM_734B','gcc_13B','leslie3d_1116B','libquantum_1210B',
       'mcf_46B','milc_360B','omnetpp_340B','soplex_66B','sphinx3_2520B','xalancbmk_748B','zeusmp_600B']
POL = ["lru", "srrip", "drrip", "ship", "mockingjay"]
def ipc(r, a, b):
    p = r["points"]; return (p[str(b)][0] - p[str(a)][0]) / (p[str(b)][1] - p[str(a)][1])
S, L_ = D["50+200"], D["200+1000"]
def diff_ipc(pol, t, a, b):
    return 100 * (ipc(S[pol][t], a, b) / ipc(L_[pol][t], 1000 + a, 1000 + b) - 1)
def diff_speedup(pol, t, a, b):
    s = ipc(S[pol][t], a, b) / ipc(S["lru"][t], a, b)
    l = ipc(L_[pol][t], 1000 + a, 1000 + b) / ipc(L_["lru"][t], 1000 + a, 1000 + b)
    return 100 * (s / l - 1)
LENS = [10, 20, 70, 140]
def table(name, f, pols):
    print(f"\n{name}: mean |difference| by block length (trace 60-200M)")
    print("  " + "trace".ljust(18) + "".join(f"{L:>8}M" for L in LENS) + "   ratio 140M/10M (independent ~0.27)")
    rows = {}
    for t in T14:
        row = []
        for L in LENS:
            v = [abs(f(p, t, a, a + L)) for p in pols for a in range(60, 200, L)]
            row.append(st.mean(v))
        rows[t] = row
        print("  " + t.ljust(18) + "".join(f"{x:>8.2f}%" for x in row) + f"   {row[-1]/row[0]:.2f}")
    allr = [st.mean(r[i] for r in rows.values()) for i in range(len(LENS))]
    print("  " + "mean of 14".ljust(18) + "".join(f"{x:>8.2f}%" for x in allr) + f"   {allr[-1]/allr[0]:.2f}")
table("IPC, all five policies", diff_ipc, POL)
table("Per-trace speedup over LRU, four policies", diff_speedup, POL[1:])
