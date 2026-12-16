"""Which traces drive fitness differences among mj1's distinct behaviors: each trace's share of the variance
of log(fitness / seed fitness) (covariance share, sums to 1), and among behaviors above the seed, each trace's
share of the summed log gain."""
import glob, json, math, os, statistics as st
R = os.environ["AFAR_RESULTS"]; E = f"{R}/evaluations/crc2-evolve-v1/champsim_ipc"; SEED = "89b4e98155c5361e"
traces = [t["id"] for t in json.load(open("configs/experiments/crc2-evolve-v1.json"))["traces"]]
seed = {t: json.load(open(f"{E}/{SEED}/{t}.json"))["cycles"] for t in traces}
beh = {}
for sp in glob.glob(f"{E}/*/summary.json"):
    s = json.load(open(sp))
    if s.get("campaign_id") != "crc2-evolve-mj1" or s.get("status") != "completed" or (s.get("screen") or {}).get("matched"):
        continue
    d = os.path.dirname(sp)
    try:
        cyc = {t: json.load(open(f"{d}/{t}.json"))["cycles"] for t in traces}
    except (OSError, KeyError):
        continue
    if all(cyc.values()):
        beh.setdefault(tuple(cyc[t] for t in traces), cyc)
rows = list(beh.values()); n = len(traces)
contrib = [{t: math.log(seed[t] / c[t]) / n for t in traces} for c in rows]   # per-trace part of log geomean gain
tot = [sum(x.values()) for x in contrib]; vt = st.pvariance(tot); mt = st.mean(tot)
print(f"{len(rows)} distinct behaviors; {sum(x > 0 for x in tot)} above the seed")
above = [x for x, s in zip(contrib, tot) if s > 0]; sa = sum(sum(x.values()) for x in above)
print("trace\tvar_share\tgain_share_above_seed\tmean_gain_above_seed_pct")
for t in sorted(traces, key=lambda t: -sum((x[t] - st.mean(y[t] for y in contrib)) * (s - mt) for x, s in zip(contrib, tot))):
    mtt = st.mean(x[t] for x in contrib)
    cov = sum((x[t] - mtt) * (s - mt) for x, s in zip(contrib, tot)) / len(contrib)
    g = sum(x[t] for x in above)
    print(f"{t}\t{cov / vt:.3f}\t{g / sa:.3f}\t{100 * n * g / len(above):.3f}")
