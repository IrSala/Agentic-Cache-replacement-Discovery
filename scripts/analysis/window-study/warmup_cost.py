"""Wall time per million instructions: warmup vs simulation, same instructions, same job."""
import json, sys, statistics as st
D = json.load(open(sys.argv[1]))
T14 = ['GemsFDTD_109B','astar_163B','bzip2_183B','cactusADM_734B','gcc_13B','leslie3d_1116B','libquantum_1210B',
       'mcf_46B','milc_360B','omnetpp_340B','soplex_66B','sphinx3_2520B','xalancbmk_748B','zeusmp_600B']
def seg_s(r, a, b):
    p = r["points"]; return p[str(b)][2] - p[str(a)][2]
print("200M + 1B runs: warmup over trace instructions 0-200M vs simulation of the same 200M (second pass, run 1000-1200M)")
print(f"{'trace':18s} {'warm s/M':>9s} {'sim s/M same':>13s} {'ratio':>6s} {'sim s/M all 1B':>15s}")
rat_all, tot = [], {"w": 0, "s": 0}
for t in T14:
    ws, ss, sa = [], [], []
    for pol, runs in D["200+1000"].items():
        r = runs[t]; ws.append(r["warmup_s"] / 200); ss.append(seg_s(r, 1000, 1200) / 200); sa.append(r["sim_s"] / 1000)
    w, s, a = st.median(ws), st.median(ss), st.median(sa)
    rat_all += [x / y for x, y in zip(ws, ss)]; tot["w"] += w; tot["s"] += a
    print(f"{t:18s} {w:9.2f} {s:13.2f} {w/s:6.2f} {a:15.2f}")
print(f"ratio warm/sim over 70 runs: median {st.median(rat_all):.2f}, range {min(rat_all):.2f}-{max(rat_all):.2f}")
print(f"14-trace sum: warmup {tot['w']:.1f} s/M, simulation {tot['s']:.1f} s/M -> per 10M: warm {tot['w']*10/3600:.2f} CPU-h, sim {tot['s']*10/3600:.2f} CPU-h")
for L in ("20+50", "50+200"):
    W = int(L.split("+")[0])
    r = [D[L][p][t]["warmup_s"] / W / (D[L][p][t]["sim_s"] / int(L.split("+")[1])) for p in D[L] for t in T14 if t in D[L][p]]
    print(f"{L}: warm/sim per instruction median {st.median(r):.2f} (different regions)")
