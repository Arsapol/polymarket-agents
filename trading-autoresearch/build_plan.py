"""
build_plan.py — Week-by-week implementation roadmap.
Run: python build_plan.py  to print the full plan.

FORK DELTA SUMMARY: original autoresearch → trading-autoresearch
================================================================

PREPARE.PY → PREPARE_TRADING.PY
--------------------------------
REMOVED:
  - HuggingFace climbmix-400b download (download_single_shard, download_data)
  - BPE tokenizer training (train_tokenizer, rustbpe, tiktoken)
  - text_iterator() (yields raw text documents)
  - evaluate_bpb() (bits-per-byte metric)
  - BASE_URL, MAX_SHARD, VAL_SHARD, VAL_FILENAME, VOCAB_SIZE=8192

ADDED:
  - Polymarket API fetchers: fetch_markets(), fetch_clob_trades()
  - OHLCV resampler: trades_to_bars() (5-min bars from raw CLOB trades)
  - Feature engineering: engineer_features() (returns, momentum, vol_ma5)
  - Integer tokenizer: quantize_price(), quantize_volume(), direction_token()
  - rows_to_token_sequence() → flat int list instead of BPE token list
  - write_shard() writes parquet with "tokens" column (list<int16>)
  - evaluate_trading_metric() replaces evaluate_bpb()
    Metric: val_neg_sharpe (negative annualized Sharpe of Kelly strategy)
  - VOCAB_SIZE = 157 (price bins + vol bins + direction + special)
  - DATA_DIR = ~/.cache/trading-autoresearch/data/

TRAIN.PY → TRAIN_TRADING.PY
----------------------------
REUSED VERBATIM (no changes needed):
  - MuonAdamW optimizer (full Newton-Schulz implementation)
  - RoPE (build_rope, apply_rotary)
  - Sliding window attention (CausalSelfAttention with window_size param)
  - MQA (n_kv_head < n_head repeat_interleave pattern)
  - LR schedule (trapezoidal warmup/warmdown)
  - Training loop structure (grad accumulation, clip, step)
  - MPS device detection and autocast handling

CHANGED:
  - GPT.forward(): from next-token prediction (cross_entropy over T positions)
    to direction classification (last-position logits vs scalar target y)
    OLD: loss = F.cross_entropy(logits.view(-1, V), targets.view(-1))
    NEW: logits = lm_head(x[:, -1, :])  # last position only
         loss = F.cross_entropy(logits, targets)  # targets is (B,) direction token
  - Output: removed per-token loss, added direction accuracy tracking
  - Checkpoint: saves model_state + config + metrics + hyperparams dict
  - Final eval: calls evaluate_trading_metric() instead of evaluate_bpb()
  - Summary: prints val_neg_sharpe/val_accuracy/val_kelly_frac instead of val_bpb
  - DEFAULT DEPTH: 6 → 6 (unchanged), HEAD_DIM: 128 → 64 (smaller for market data)
  - VOCAB_SIZE: dynamic from tokenizer → 157 (fixed constant)

NEW FILES:
  - deploy_inference.py: TradingSignalModel wrapper + FastAPI server
  - program_trading.py:  agent instruction docstring (replaces program.md)
  - build_plan.py:       this file

UNCHANGED FILES (carry over as-is):
  - pyproject.toml (same deps minus rustbpe/tiktoken if desired)


WEEK-BY-WEEK BUILD PLAN
========================

WEEK 1: DATA PIPELINE
----------------------
Goal: Have parquet shards in ~/.cache/trading-autoresearch/data/

Day 1-2: Run prepare_trading.py --num-markets 10
  - Verify CLOB API connectivity (no auth needed)
  - Check trades_to_bars() output — expect 100-500 bars per market
  - Verify parquet schema matches expected columns
  - Run: python -c "from prepare_trading import list_parquet_files; print(list_parquet_files())"

Day 3-4: Scale to 200 markets
  - Run prepare_trading.py --num-markets 200
  - Expect ~50-100 shards of 50k rows each = ~2-5M training rows
  - Spot-check: open a shard in pandas, verify yes_price in [0,1]

Day 5-7: Validate split and token distribution
  - Check train/val split ratio (should be ~80/20)
  - Visualize token frequency distribution (should see all 157 tokens)
  - Verify make_dataloader() yields correct (x, y) shapes
  - Key check: y should contain UP/DOWN/FLAT tokens (151/152/153) only

Deliverable: 50+ parquet shards, make_dataloader("train") and make_dataloader("val")
both yield correct batches without error.


WEEK 2: ADAPT TRAIN_TRADING.PY
-------------------------------
Goal: train_trading.py runs 5 min, produces valid val_neg_sharpe

Day 1-2: Get baseline running
  - Run: uv run train_trading.py 2>&1 | tee run.log
  - Fix any import/shape errors
  - Expected first val_neg_sharpe: anywhere from -0.1 to +0.5 (random init range)

Day 3-4: Validate evaluate_trading_metric()
  - Manually verify Sharpe calculation on toy data
  - Check kelly_frac is < 0.5 (if > 0.5 model is overconfident)
  - Verify no look-ahead: model trained on x[:, :-1] only

Day 5-7: First hyperparameter sweep (manual)
  - Try DEPTH 4/6/8, ASPECT_RATIO 32/64
  - Try MATRIX_LR 0.01/0.02/0.05
  - Document results in a results log file

Deliverable: Reproducible baseline. val_neg_sharpe should be negative
(i.e. model has some edge). If still positive after tuning, debug data pipeline.


WEEK 3: FIRST OVERNIGHT AUTORESEARCH RUN
------------------------------------------
Goal: Claude agent discovers the best architecture automatically

Day 1: Set up agent loop
  - Create a Claude project prompt pointing to train_trading.py + program_trading.py
  - Give the agent: program_trading.py (instructions) + current train_trading.py
  - Agent loop: read result → hypothesize → modify train_trading.py → run → log

Day 2-5: Run overnight (8-10 hours)
  - ~60-80 experiments per night (5 min each)
  - Agent explores: architecture depth, loss functions, token packing
  - Monitor: watch -n 30 'grep val_neg_sharpe run.log | tail -5'

Day 6-7: Analyze results
  - grep val_neg_sharpe across all run logs
  - Find best checkpoint in models/
  - Run deploy_inference.py --checkpoint <best> to verify latency < 10ms

Deliverable: Best checkpoint with val_neg_sharpe < -0.5 (Sharpe > 0.5 on val set).
If not achieved, extend to Week 4 and investigate data quality.


WEEK 4: LIVE BOT INTEGRATION
------------------------------
Goal: Live bot uses autoresearch model for signal generation

Day 1-2: Wire TradingSignalModel into bot
  - Import TradingSignalModel from deploy_inference.py
  - Replace existing signal logic with: signal = model.predict(recent_bars)
  - Bot reads kelly_size from signal and scales position accordingly

Day 3-4: Paper trading validation
  - Run bot in paper trading mode for 48 hours
  - Compare live P&L vs backtest Sharpe expectation
  - Check signal latency is < 10ms (within API timeout budget)

Day 5-7: Productionize
  - Add model reload on SIGHUP (zero-downtime update after new overnight run)
  - Add signal logging (timestamp, market_id, signal, confidence, actual_outcome)
  - Set up nightly cron: python prepare_trading.py && uv run train_trading.py

Deliverable: Bot running live with autoresearch model. Nightly retraining
automatically updates the checkpoint if new val_neg_sharpe improves.


LATENCY ANALYSIS
================
Model size:    ~12M params (DEPTH=6, ASPECT_RATIO=64)
Sequence:      512 tokens
MPS inference: ~3-5ms (MPS kernel launch ~1ms + matmuls ~2-4ms)
FastAPI round trip: +2-3ms HTTP overhead (localhost)
Total:         <10ms budget — achievable without ONNX export

If latency > 10ms: reduce DEPTH to 4 or ASPECT_RATIO to 32.
ONNX export: use torch.onnx.export() if CoreML acceleration is needed,
but PyTorch MPS is already near-optimal for M-series silicon.

POLYMARKET DATA SOURCES
========================
Primary:   CLOB REST API  https://clob.polymarket.com/trades?token_id=<id>
           No auth, 2000 trades per request, ~6 months history per market
Markets:   Gamma API      https://gamma-api.polymarket.com/markets
           Filter: active=false (resolved only), order by volume
The Graph: Subgraph       https://api.thegraph.com/subgraphs/name/polymarket/polymarket
           More history but requires GraphQL queries — use as supplement
"""

if __name__ == "__main__":
    print(__doc__)
