"""Parse ChampSim heartbeat logs of every run length into one JSON.

For each (length, policy, trace): the simulation-phase timeline as
{position_M: [instructions, cycles, seconds]} plus warmup/simulation wall time.
Positions are run coordinates (warmup starts at instruction 0).
"""
import json, os, re, sys
R = os.environ["AFAR_RESULTS"]
HB = re.compile(r"^(Heartbeat|Warmup finished|Simulation finished|Simulation complete) CPU 0 instructions: (\d+) cycles: (\d+).*Simulation time: (\d+) hr (\d+) min (\d+) sec")
SRC = {  # length -> policy -> raw dir
    "10+10":  {p: f"calibration/crc2-cal-L1-v1/builtin-{p}/raw" for p in ("lru", "srrip", "drrip", "ship")},
    "20+50":  {**{p: f"calibration/crc2-cal-L2-v1/builtin-{p}/raw" for p in ("lru", "srrip", "drrip", "ship")},
               "mockingjay": "evaluations/crc2-evolve-v1/champsim_ipc/89b4e98155c5361e/raw"},
    "50+200": {**{p: f"calibration/crc2-cal-ref-v1/builtin-{p}/raw" for p in ("lru", "srrip", "drrip", "ship")},
               "mockingjay": "calibration/crc2-validate-v1/378e4f2e6345ad14/raw"},
    "200+1000": {"lru": "baselines/crc2-final-v1/raw", "mockingjay": "calibration/crc2-final-v1/378e4f2e6345ad14/raw",
                 **{p: f"calibration/crc2-final-v1/builtin-{p}/raw" for p in ("srrip", "drrip", "ship")}},
}
out = {}
for length, pols in SRC.items():
    W = int(length.split("+")[0]) * 10**6
    for pol, d in pols.items():
        for f in sorted(os.listdir(f"{R}/{d}")):
            if not f.endswith(".log"): continue
            trace = f[:-4]
            pts, wend, send = {}, None, None
            for line in open(f"{R}/{d}/{f}", errors="replace"):
                m = HB.match(line)
                if not m: continue
                kind, ins, cyc = m.group(1), int(m.group(2)), int(m.group(3))
                sec = int(m.group(4)) * 3600 + int(m.group(5)) * 60 + int(m.group(6))
                if kind == "Warmup finished":
                    wend = (ins, cyc, sec); pts[round(ins / 1e6)] = [ins, cyc, sec]
                elif kind.startswith("Simulation"):
                    send = (wend[0] + ins, wend[1] + cyc, sec); pts[round(send[0] / 1e6)] = list(send)
                elif wend and ins > W:
                    pts.setdefault(round(ins / 1e6), [ins, cyc, sec])
            if not (wend and send):
                print("incomplete", length, pol, trace, file=sys.stderr); continue
            out.setdefault(length, {}).setdefault(pol, {})[trace] = {
                "warmup_s": wend[2], "sim_s": send[2] - wend[2], "points": pts}
json.dump(out, open(sys.argv[1], "w"))
for length in out:
    print(length, {p: len(v) for p, v in out[length].items()})
