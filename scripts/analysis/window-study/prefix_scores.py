"""Scores at 50M warmup + N simulated instructions, read from the heartbeats of existing 50M + 200M runs.
A 50M + N run is the first N instructions of a 50M + 200M run (same trace stream, same untimed warmup),
so its IPC is (instructions, cycles) at the 50M+N heartbeat minus those at the end of warmup."""
import glob, json, math, os, re, sys
R = os.environ["AFAR_RESULTS"]; CAL = f"{R}/calibration"
traces = [t["id"] for t in json.load(open("configs/experiments/crc2-evolve-v1.json"))["traces"]]
HB = re.compile(r"^Heartbeat CPU 0 instructions: (\d+) cycles: (\d+)")
WF = re.compile(r"^Warmup finished CPU 0 instructions: (\d+) cycles: (\d+)")
SF = re.compile(r"^Simulation finished CPU 0 instructions: (\d+) cycles: (\d+)")

def prefixes(log):
    """{N in millions: ipc of the first N simulated instructions}, plus 'final' from the finish line."""
    w = None; out = {}
    for line in open(log, errors="replace"):
        m = WF.match(line)
        if m: w = (int(m[1]), int(m[2])); continue
        m = HB.match(line)
        if m and w:
            i, c = int(m[1]), int(m[2]); n = round((i - w[0]) / 1e6)
            if n > 0: out[n] = (i - w[0]) / (c - w[1])
        m = SF.match(line)
        if m: out["final"] = int(m[1]) / int(m[2])
    return out

pol = {"lru": f"{CAL}/crc2-validate-v1/../crc2-cal-ref-v1/builtin-lru", "srrip": f"{CAL}/crc2-cal-ref-v1/builtin-srrip",
       "drrip": f"{CAL}/crc2-cal-ref-v1/builtin-drrip", "ship": f"{CAL}/crc2-cal-ref-v1/builtin-ship",
       "mockingjay": f"{CAL}/crc2-validate-v1/378e4f2e6345ad14"}
for cid, name in [("c1e19ac19bf9b4fa", "mj1-g15"), ("3e5c1fc917a5834e", "mj1-g7"), ("e3493cf62daf2240", "mj1-g19"),
                  ("1d815feb0b1bfa74", "mj1-g11"), ("7655679b27cfd375", "mj1-g24")]:
    pol[name] = f"{CAL}/crc2-validate-v1/{cid}"
data = {p: {t: prefixes(f"{d}/raw/{t}.log") for t in traces} for p, d in pol.items()}
# LRU from the validate baselines too, to check the two agree
vb = {t: prefixes(f"{R}/baselines/crc2-validate-v1/raw/{t}.log") for t in traces}
same = all(abs(vb[t]["final"] - data["lru"][t]["final"]) < 1e-12 for t in traces)
print("LRU: calibration run and validate baseline final IPC identical on all 14 traces:", same, file=sys.stderr)
# check: heartbeat at 200M equals the finish line
for p in data:
    for t in traces:
        d = data[p][t]
        if 200 in d and abs(d[200] / d["final"] - 1) > 1e-6:
            print("mismatch", p, t, d[200], d["final"], file=sys.stderr)
Ns = [10, 20, 50, 100, 150, "final"]
def score(p, n):
    return math.exp(sum(math.log(data[p][t][n] / data["lru"][t][n]) for t in traces) / len(traces))
print("policy\t" + "\t".join(f"50M+{n}M" if n != "final" else "50M+200M" for n in Ns))
for p in pol:
    print(p + "\t" + "\t".join(f"{score(p, n):.6f}" for n in Ns))
json.dump({p: {t: {str(k): v for k, v in d.items()} for t, d in data[p].items()} for p in data},
          open(sys.argv[1], "w"))
