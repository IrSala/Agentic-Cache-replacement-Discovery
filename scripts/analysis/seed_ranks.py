"""Does a ranking made under one placement seed hold under the others? (docs/score-noise.md, result 6)

For the mj1 candidates run under placement seeds 1-4, scores each seed's per-trace gains over
Mockingjay with every version in evaluator.robust_rank, and compares the order with the candidates'
mean gain over the other three seeds (Kendall tau). Seed 1 is the one mj1 searched under.

Reads $AFAR_RESULTS/analysis/score-noise-v1.json (make measure-offline). From the repo root:
    .venv/evaluator/bin/python scripts/analysis/seed_ranks.py
"""
import json
import os
import statistics
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from evaluator import robust_rank  # noqa: E402

SEEDS = ("1", "2", "3", "4")

analysis = Path(os.environ["AFAR_RESULTS"]) / "analysis"
noise = json.loads((analysis / "score-noise-v1.json").read_text())
variants = noise["variants"]
traces = list(noise["traces"])
weights = [1 / max(noise["traces"][t]["mockingjay"]["placement"], 0.1) ** 2 for t in traces]   # as robust_rank's
gains = {c: {s: [v["traces"][t]["by_seed"][s] for t in traces] for s in SEEDS} for c, v in variants.items()}

print("Order under one seed against the mean gain under the other three (Kendall tau)")
print(f"  {'version':11s} " + " ".join(f"seed {s}" for s in SEEDS) + "   scores under seed 1")
for name, score in robust_rank.versions(weights).items():
    taus = []
    for s in SEEDS:
        others = [statistics.mean(statistics.mean(gains[c][o]) for o in SEEDS if o != s) for c in gains]
        taus.append(robust_rank.kendall_tau([score(gains[c][s]) for c in gains], others))
    print(f"  {name:11s} " + " ".join(f"{t:+6.2f}" for t in taus) + "   "
          + "  ".join(f"{variants[c]['name']} {score(gains[c]['1']):+.3f}" for c in gains))

print("\nPer trace, gain over Mockingjay under seeds 1-4 (log points)")
for i, t in enumerate(traces):
    print(f"  {t:17s} " + " | ".join(f"{variants[c]['name'][:4]} " + " ".join(f"{gains[c][s][i]:+5.2f}" for s in SEEDS)
                                     for c in gains))
