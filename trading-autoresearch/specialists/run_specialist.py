"""Specialist autoresearch runner.

Usage:
    python trading-autoresearch/specialists/run_specialist.py --category crypto
    python trading-autoresearch/specialists/run_specialist.py --category politics
    python trading-autoresearch/specialists/run_specialist.py --regime high_volatility
    python trading-autoresearch/specialists/run_specialist.py --regime near_resolution

Runs the standard autoresearch loop (edit train.py → run → measure val_metric → keep/revert)
but scoped to one specialist's data slice.

Val metric by specialist:
  crypto           → val_sharpe (fast, price-driven)
  politics         → val_brier (probabilistic calibration)
  sports           → val_log_loss (same-day resolution)
  weather_science  → val_brier
  high_volatility  → val_sharpe
  near_resolution  → val_convergence_acc (% of last-hour trades that go toward 0/1)

Checkpoints are saved to:
  checkpoints/<category_or_regime>/best_model.pt
  checkpoints/<category_or_regime>/config.json
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
from pathlib import Path

SPECIALISTS = {
    "categories": ["crypto", "politics", "sports", "weather_science", "other"],
    "regimes": ["high_volatility", "near_resolution", "low_volatility"],
}

VAL_METRIC = {
    "crypto": "val_sharpe",
    "politics": "val_brier",
    "sports": "val_log_loss",
    "weather_science": "val_brier",
    "other": "val_sharpe",
    "high_volatility": "val_sharpe",
    "near_resolution": "val_convergence_acc",
    "low_volatility": "val_sharpe",
}

CHECKPOINT_DIR = Path(__file__).parent.parent.parent / "checkpoints"


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Run autoresearch for one specialist")
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--category", choices=SPECIALISTS["categories"])
    group.add_argument("--regime", choices=SPECIALISTS["regimes"])
    parser.add_argument("--max-experiments", type=int, default=100)
    parser.add_argument("--time-budget-minutes", type=int, default=5)
    return parser.parse_args()


def specialist_key(args: argparse.Namespace) -> str:
    return args.category or args.regime


def checkpoint_dir(key: str) -> Path:
    d = CHECKPOINT_DIR / key
    d.mkdir(parents=True, exist_ok=True)
    return d


def run_experiment(key: str, experiment_n: int, time_budget_min: int) -> dict:
    """
    Runs one training experiment. Returns dict with val_metric value and status.
    Mirrors the autoresearch loop: edit train.py → run → grep metric → keep/revert.
    """
    log_file = checkpoint_dir(key) / f"run_{experiment_n:04d}.log"
    metric_key = VAL_METRIC[key]

    result = subprocess.run(
        [sys.executable, "train_trading.py",
         f"--specialist={key}",
         f"--time-budget={time_budget_min}",
         f"--log={log_file}"],
        capture_output=True, text=True,
        cwd=Path(__file__).parent.parent,
    )

    if result.returncode != 0:
        return {"status": "crash", "metric": None, "experiment": experiment_n}

    # Parse metric from log (format: "val_metric: 0.1234")
    for line in log_file.read_text().splitlines():
        if line.startswith(f"{metric_key}:"):
            try:
                val = float(line.split(":")[1].strip())
                return {"status": "ok", "metric": val, "experiment": experiment_n, "metric_key": metric_key}
            except ValueError:
                pass

    return {"status": "no_metric", "metric": None, "experiment": experiment_n}


def save_results_tsv(key: str, results: list[dict]) -> None:
    tsv_path = checkpoint_dir(key) / "results.tsv"
    with tsv_path.open("w") as f:
        f.write("experiment\tstatus\tmetric\n")
        for r in results:
            f.write(f"{r['experiment']}\t{r['status']}\t{r.get('metric', '')}\n")


def main() -> None:
    args = parse_args()
    key = specialist_key(args)
    metric_key = VAL_METRIC[key]
    # Lower is better for brier/log_loss; higher is better for sharpe/convergence_acc
    higher_is_better = metric_key in ("val_sharpe", "val_convergence_acc")

    best_metric: float | None = None
    results: list[dict] = []

    print(f"[autoresearch] specialist={key}  metric={metric_key}  max_experiments={args.max_experiments}")

    for n in range(1, args.max_experiments + 1):
        r = run_experiment(key, n, args.time_budget_minutes)
        results.append(r)
        save_results_tsv(key, results)

        if r["status"] != "ok" or r["metric"] is None:
            print(f"  [{n:03d}] {r['status']} — skipping")
            continue

        val = r["metric"]
        improved = (
            best_metric is None
            or (higher_is_better and val > best_metric)
            or (not higher_is_better and val < best_metric)
        )

        if improved:
            best_metric = val
            print(f"  [{n:03d}] IMPROVED  {metric_key}={val:.6f}  (best so far)")
            # Checkpoint is saved by train_trading.py itself when --checkpoint flag passed
        else:
            print(f"  [{n:03d}] no improvement  {metric_key}={val:.6f}  (best={best_metric:.6f})")
            # train_trading.py will git reset back to last good commit

    print(f"\n[autoresearch] Done. Best {metric_key}={best_metric}")
    # Write summary for the model registry
    summary = {"specialist": key, "metric_key": metric_key, "best_metric": best_metric, "n_experiments": len(results)}
    (checkpoint_dir(key) / "summary.json").write_text(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
