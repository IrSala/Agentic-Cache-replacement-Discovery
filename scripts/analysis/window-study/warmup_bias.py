"""Cold-start bias: the same trace instructions measured after a short warmup vs after ~1B of history.

The 200M + 1B run reads the ~1B-instruction trace once, wraps, and simulates trace 0-200M again
as run positions 1000-1200M. So trace region [a, b] appears in a short run (history a) and in the
long run at [1000+a, 1000+b] (history ~1000+a)."""
import json, sys, math, statistics as st
D = json.load(open(sys.argv[1]))
T14 = ['GemsFDTD_109B','astar_163B','bzip2_183B','cactusADM_734B','gcc_13B','leslie3d_1116B','libquantum_1210B',
       'mcf_46B','milc_360B','omnetpp_340B','soplex_66B','sphinx3_2520B','xalancbmk_748B','zeusmp_600B']
def ipc(r, a, b):
    p = r["points"]; return (p[str(b)][0] - p[str(a)][0]) / (p[str(b)][1] - p[str(a)][1])
# 1. alignment: does run position 1000+a hold trace position a? correlate LRU 10M-segment IPC
print("alignment (LRU, segments of trace 50-200M): mean |IPC diff| by offset")
for off in (-10, 0, 10):
    d = [abs(ipc(D["50+200"]["lru"][t], a, a + 10) / ipc(D["200+1000"]["lru"][t], 1000 + a + off, 1010 + a + off) - 1)
         for t in T14 for a in range(60, 190, 10)]
    print(f"  offset {off:+d}M: {100*st.mean(d):.2f}%")
# 2. bias by region
cases = [("10+10", 10, 20), ("20+50", 20, 30), ("20+50", 20, 70), ("50+200", 50, 60), ("50+200", 50, 200)]
pols = ["srrip", "drrip", "ship", "mockingjay"]
for L, a, b in cases:
    ip, sp, gm = [], [], {}
    for pol in ["lru"] + pols:
        if pol not in D[L]: continue
        for t in T14:
            s, l = ipc(D[L][pol][t], a, b), ipc(D["200+1000"][pol][t], 1000 + a, 1000 + b)
            ip.append(100 * (s / l - 1))
            if pol != "lru":
                ss = s / ipc(D[L]["lru"][t], a, b); ls = l / ipc(D["200+1000"]["lru"][t], 1000 + a, 1000 + b)
                sp.append(100 * (ss / ls - 1)); gm.setdefault(pol, []).append(math.log(ss / ls))
    g = {p: 100 * (math.exp(sum(v) / len(v)) - 1) for p, v in gm.items()}
    print(f"\ntrace {a}-{b}M after {a}M warmup vs after ~1B history ({L} run):")
    print(f"  IPC: mean {st.mean(ip):+.2f}%, mean |diff| {st.mean(map(abs, ip)):.2f}%, max |diff| {max(map(abs, ip)):.2f}%")
    print(f"  per-trace speedup over LRU: mean |diff| {st.mean(map(abs, sp)):.2f}%, max |diff| {max(map(abs, sp)):.2f}%")
    print("  14-trace geomean speedup bias: " + ", ".join(f"{p} {v:+.2f}%" for p, v in g.items()))
