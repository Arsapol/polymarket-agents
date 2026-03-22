#!/usr/bin/env bash
# run_overnight.sh — Runs the autoresearch training loop overnight.
#
# Usage:
#   bash run_overnight.sh [--category CATEGORY] [--runs N]
#
# To make executable (run once):
#   chmod +x run_overnight.sh

set -euo pipefail

export KMP_DUPLICATE_LIB_OK=TRUE

# ── Defaults ────────────────────────────────────────────────────────────────
CATEGORY="crypto"
RUNS=100

# ── Argument parsing ─────────────────────────────────────────────────────────
while [[ $# -gt 0 ]]; do
    case "$1" in
        --category)
            CATEGORY="$2"
            shift 2
            ;;
        --runs)
            RUNS="$2"
            shift 2
            ;;
        *)
            echo "Unknown argument: $1"
            exit 1
            ;;
    esac
done

# ── Setup ────────────────────────────────────────────────────────────────────
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
LOG_DIR="$SCRIPT_DIR/logs"
mkdir -p "$LOG_DIR"

LOG_FILE="$LOG_DIR/overnight_$(date +%Y%m%d_%H%M%S).log"

# Redirect all output to both terminal and log file
exec > >(tee -a "$LOG_FILE") 2>&1

echo "============================================"
echo " Overnight autoresearch run"
echo " Category : $CATEGORY"
echo " Runs      : $RUNS"
echo " Log       : $LOG_FILE"
echo " Started   : $(date)"
echo "============================================"

# ── Loop ─────────────────────────────────────────────────────────────────────
succeeded=0
best_sharpe=""

for ((i = 1; i <= RUNS; i++)); do
    echo ""
    echo "[Run $i/$RUNS] Starting experiment - $(date)"

    set +e
    run_output=$(python "$SCRIPT_DIR/train_trading.py" --category "$CATEGORY" 2>&1)
    exit_code=$?
    set -e

    echo "$run_output"

    if [[ $exit_code -ne 0 ]]; then
        echo "[Run $i/$RUNS] WARNING: train_trading.py exited with code $exit_code — continuing."
    else
        succeeded=$((succeeded + 1))

        # Extract val_neg_sharpe from output (expects a line like "val_neg_sharpe: <value>")
        sharpe_line=$(echo "$run_output" | grep -oP 'val_neg_sharpe[:\s=]+\K[-0-9.]+' | tail -1 || true)
        if [[ -n "$sharpe_line" ]]; then
            echo "[Run $i/$RUNS] val_neg_sharpe: $sharpe_line"
            # Track the best (lowest) val_neg_sharpe
            if [[ -z "$best_sharpe" ]]; then
                best_sharpe="$sharpe_line"
            else
                if python3 -c "import sys; sys.exit(0 if float('$sharpe_line') < float('$best_sharpe') else 1)" 2>/dev/null; then
                    best_sharpe="$sharpe_line"
                fi
            fi
        else
            echo "[Run $i/$RUNS] val_neg_sharpe: (not found in output)"
        fi
    fi

    if [[ $i -lt $RUNS ]]; then
        sleep 2
    fi
done

# ── Summary ──────────────────────────────────────────────────────────────────
failed=$((RUNS - succeeded))
echo ""
echo "============================================"
echo " Overnight run complete - $(date)"
echo " Total runs : $RUNS"
echo " Succeeded  : $succeeded"
echo " Failed     : $failed"
echo " Best val_neg_sharpe: ${best_sharpe:-(none recorded)}"
echo "============================================"
