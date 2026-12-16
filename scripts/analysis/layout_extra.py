"""Extra numbers for the layout study write-up: cost, wall time, LLC MPKI spread beside IPC spread."""
import glob, json, os, datetime, statistics

R = os.environ["AFAR_RESULTS"]
POL = ("lru", "srrip", "drrip", "ship", "mockingjay")
MJ = "89b4e98155c5361e"


def path(seed, pol, trace):
    if seed == 1:
        base = R + f"/evaluations/crc2-evolve-v1/champsim_ipc/{MJ}/" if pol == "mockingjay" else R + f"/calibration/crc2-cal-L2-v1/builtin-{pol}/"
    else:
        base = R + f"/calibration/crc2-layout-s{seed}-v1/" + (MJ + "/" if pol == "mockingjay" else f"builtin-{pol}/")
    return base + trace + ".json"


def metrics(r):
    return r.get("metrics") or r


traces = sorted(os.path.basename(p)[:-5] for p in glob.glob(R + "/calibration/crc2-layout-s2-v1/builtin-lru/*.json")
                if not os.path.basename(p).startswith("summary-"))
run_s = 0.0; build_s = 0.0; mtimes = []
for s in (2, 3, 4):
    for pol in POL:
        for t in traces:
            p = path(s, pol, t); r = json.load(open(p))
            run_s += r.get("run_seconds") or metrics(r).get("run_seconds") or 0
            build_s += r.get("build_seconds") or metrics(r).get("build_seconds") or 0
            mtimes.append(os.path.getmtime(p))
print(f"run CPU-h {run_s/3600:.1f}, build CPU-h {build_s/3600:.2f}, last record {datetime.datetime.fromtimestamp(max(mtimes))}")
print(f"first record {datetime.datetime.fromtimestamp(min(mtimes))}")

def spread(xs):
    return 100 * (max(xs) - min(xs)) / statistics.mean(xs)

print(f"\n{'trace':12s}" + "".join(f"{p:>22s}" for p in POL))
print(f"{'':12s}" + "".join(f"{'ipc / mpki spread':>22s}" for p in POL))
agg = {p: [] for p in POL}
for t in traces:
    row = f"{t.split('_')[0]:12s}"
    for pol in POL:
        ipc = []; mpki = []
        for s in (1, 2, 3, 4):
            m = metrics(json.load(open(path(s, pol, t))))
            ipc.append(m["ipc"]); mpki.append(m["llc_demand_mpki"])
        a, b = spread(ipc), spread(mpki)
        agg[pol].append((a, b))
        row += f"{a:10.2f}% /{b:7.2f}%  "
    print(row)
print("mean        " + "".join(f"{statistics.mean(x for x, _ in agg[p]):10.2f}% /{statistics.mean(y for _, y in agg[p]):7.2f}%  " for p in POL))
