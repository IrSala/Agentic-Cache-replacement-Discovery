"""Where in a 50M + 200M run do mj1's candidates gain on Mockingjay? (docs/score-noise.md, result 7)

For the seven candidates run at 50M + 200M (jobs 164531 and 185505), prints the suite gain over
Mockingjay in log points: over the whole run, with and without sphinx3, per 50M simulated segment,
and cumulatively; then the per-trace gains, and cactusADM and sphinx3 by segment.

Reads the run-stats table (make measure-offline). From the repo root:
    .venv/evaluator/bin/python scripts/analysis/validation_segments.py
"""
import os
import statistics
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from evaluator import run_stats, score_noise  # noqa: E402

VALIDATION = "calibration/crc2-validate-v1/"
MOCKINGJAY = VALIDATION + score_noise.FIXED_MJ
TRACES = score_noise.TRACES
NO_SPHINX = [t for t in TRACES if t != "sphinx3_2520B"]
SEGMENTS = [(a, a + 50) for a in range(0, 200, 50)]           # simulated millions after the 50M warmup

table = run_stats.load_table(Path(os.environ["AFAR_RESULTS"]) / "analysis" / run_stats.TABLE_NAME)


def gain(cid, trace, window=None):
    cand, base = table[(VALIDATION + cid, trace)], table[(MOCKINGJAY, trace)]
    if window is None:
        return score_noise.lp(cand["stats"]["ipc"], base["stats"]["ipc"])
    return score_noise.lp(run_stats.ipc_window(cand, *window), run_stats.ipc_window(base, *window))


def suite(cid, window=None, traces=TRACES):
    return statistics.mean(gain(cid, t, window) for t in traces)


def row(values, width=7, digits=2):
    return " ".join(f"{v:+{width}.{digits}f}" for v in values)


names = score_noise.VALIDATED
print("Suite gain over Mockingjay at 50M + 200M, log points")
print(f"  {'':9s} {'whole':>7s} {'no sphinx3':>10s} |  by 50M simulated segment       | the same without sphinx3")
for cid, name in names.items():
    print(f"  {name:9s} {suite(cid):+7.3f} {suite(cid, None, NO_SPHINX):+10.3f} | "
          f"{row(suite(cid, w) for w in SEGMENTS)} | {row(suite(cid, w, NO_SPHINX) for w in SEGMENTS)}")
print("\nCumulative: the suite gain if the run had stopped after N million simulated instructions")
lengths = (10, 20, 30, 50, 100, 150, 200)
print(f"  {'N':9s} " + " ".join(f"{n:7d}" for n in lengths))
for cid, name in names.items():
    print(f"  {name:9s} " + row(suite(cid, (0, n)) for n in lengths))
print("\nPer trace, the whole run")
print(f"  {'':17s} " + " ".join(f"{n[:7]:>7s}" for n in names.values()))
for t in TRACES:
    print(f"  {t:17s} " + row(gain(cid, t) for cid in names))
for t in ("cactusADM_734B", "sphinx3_2520B"):
    print(f"\n{t} by 50M simulated segment")
    for cid, name in names.items():
        print(f"  {name:9s} " + row(gain(cid, t, w) for w in SEGMENTS))
