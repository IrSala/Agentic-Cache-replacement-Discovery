"""Per-trace profile of crc2-evolve-v1: LRU's memory behavior (raw ChampSim JSON), the Mockingjay seed's
change, and how each trace moved across crc2-evolve-mj1's completed candidates (distinct behaviors)."""
import glob, json, math, os, statistics as st, sys
R = os.environ["AFAR_RESULTS"]
B = f"{R}/baselines/crc2-evolve-v1"
E = f"{R}/evaluations/crc2-evolve-v1/champsim_ipc"
SEED = "89b4e98155c5361e"
traces = [t["id"] for t in json.load(open("configs/experiments/crc2-evolve-v1.json"))["traces"]]

def raw_stats(path):
    d = json.load(open(path)); d = d[0] if isinstance(d, list) else d
    s = d["roi"]; llc = s["LLC"]; core = s["cores"][0]; ki = core["instructions"] / 1000.0
    g = lambda c, t, k: c[t][k][0]
    out = {"ipc": core["instructions"] / core["cycles"]}
    for t in ("LOAD", "RFO", "WRITE"):
        out[f"{t}_apki"] = (g(llc, t, "hit") + g(llc, t, "miss")) / ki
        out[f"{t}_mpki"] = g(llc, t, "miss") / ki
    out["miss_lat"] = llc["miss latency"]
    dr = s["DRAM"][0]; rq = dr["RQ ROW_BUFFER_HIT"] + dr["RQ ROW_BUFFER_MISS"]
    out["dram_rq_rowhit"] = dr["RQ ROW_BUFFER_HIT"] / rq if rq else float("nan")
    out["l2_mpki"] = sum(g(s["cpu0_L2C"], t, "miss") for t in ("LOAD", "RFO")) / ki
    return out

def rec(path):
    r = json.load(open(path)); return r if r.get("status") == "completed" else None

# mj1 completed candidates, per trace (distinct behaviors by full cycle tuple)
cands = {}
for sp in glob.glob(f"{E}/*/summary.json"):
    s = json.load(open(sp))
    if s.get("campaign_id") != "crc2-evolve-mj1" or s.get("status") != "completed" or s.get("screen", {}) and s["screen"].get("matched"):
        continue
    d = os.path.dirname(sp); rs = {}
    for t in traces:
        p = f"{d}/{t}.json"
        if not os.path.exists(p): break
        r = rec(p)
        if not r: break
        rs[t] = r
    if len(rs) == len(traces):
        cands[os.path.basename(d)] = rs
beh = {}
for cid, rs in cands.items():
    beh.setdefault(tuple(rs[t]["cycles"] for t in traces), cid)
print(f"mj1 fully scored candidates: {len(cands)}, distinct behaviors: {len(beh)}", file=sys.stderr)

seed = {t: rec(f"{E}/{SEED}/{t}.json") for t in traces}
rows = []
for t in traces:
    lru = rec(f"{B}/{t}.json"); lr = raw_stats(f"{B}/raw/{t}.champsim.json")
    sr = raw_stats(f"{E}/{SEED}/raw/{t}.champsim.json")
    mj_speed = lru["cycles"] / seed[t]["cycles"]           # same instructions; speedup = cycles ratio
    dmpki_seed = seed[t]["llc_demand_mpki"] / lru["llc_demand_mpki"] - 1 if lru["llc_demand_mpki"] else float("nan")
    # across distinct mj1 behaviors: IPC change vs the seed, and MPKI change vs the seed
    dipc, dmpki = [], []
    for key, cid in beh.items():
        r = cands[cid][t]
        dipc.append(seed[t]["cycles"] / r["cycles"] - 1)
        dmpki.append(r["llc_demand_mpki"] - seed[t]["llc_demand_mpki"])
    def spearman(x, y):
        rx = {v: i for i, v in enumerate(sorted(set(x)))}; ry = {v: i for i, v in enumerate(sorted(set(y)))}
        a = [rx[v] for v in x]; b = [ry[v] for v in y]
        if len(set(a)) < 2 or len(set(b)) < 2: return float("nan")
        ma, mb = st.mean(a), st.mean(b)
        num = sum((p - ma) * (q - mb) for p, q in zip(a, b))
        return num / math.sqrt(sum((p - ma) ** 2 for p in a) * sum((q - mb) ** 2 for q in b))
    moved = sum(abs(x) > 1e-4 for x in dipc)
    rows.append(dict(trace=t, lru_ipc=lru["ipc"], lru_mpki=lru["llc_demand_mpki"], lru_hit=lru["llc_hit_rate"],
        load_apki=lr["LOAD_apki"], rfo_apki=lr["RFO_apki"], wb_apki=lr["WRITE_apki"], miss_lat=lr["miss_lat"],
        rowhit=lr["dram_rq_rowhit"], mj_speedup=mj_speed, mj_dmpki=dmpki_seed, mj_hit=seed[t]["llc_hit_rate"],
        mj_misslat=sr["miss_lat"],
        mj1_moved=moved / len(dipc), mj1_dipc_min=min(dipc), mj1_dipc_max=max(dipc), mj1_dipc_sd=st.pstdev(dipc),
        rho_mpki_ipc=spearman(dmpki, [-x for x in dipc]), lru_run_s=lru["run_seconds"]))
hdr = ("trace lru_ipc lru_mpki lru_hit load_apki rfo_apki wb_apki miss_lat rowhit mj_speedup mj_dmpki mj_hit "
       "mj_misslat mj1_moved mj1_dipc_min mj1_dipc_max mj1_dipc_sd rho_mpki_ipc lru_run_s").split()
print("\t".join(hdr))
for r in sorted(rows, key=lambda r: -r["lru_mpki"]):
    print("\t".join(r["trace"] if k == "trace" else f"{r[k]:.4g}" for k in hdr))
json.dump(rows, open(sys.argv[1], "w"), indent=1)
