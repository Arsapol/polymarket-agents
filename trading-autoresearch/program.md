# trading-autoresearch

This is an autonomous research experiment: the LLM modifies the training code, runs experiments on a fixed time budget, and discovers the best trading signal model for Polymarket prediction markets.

## Setup

To set up a new experiment, work with the user to:

1. **Agree on a run tag**: propose a tag based on today's date and category (e.g. `mar22-crypto`). The branch `autoresearch/<tag>` must not already exist — this is a fresh run.
2. **Create the branch**: `git checkout -b autoresearch/<tag>` from current master.
3. **Read the in-scope files**: Read these files for full context:
   - `prepare_trading.py` — fixed constants, data pipeline, tokenizer, dataloader, evaluation metric. **Do not modify.**
   - `train_trading.py` — the file you modify. Model architecture, optimizer, training loop, output head.
4. **Verify data exists**: Check that `~/.cache/trading-autoresearch/data/` contains `.parquet` shards. If not, tell the human to run `python prepare_trading.py --num-markets 200`.
5. **Initialize results.tsv**: Create `results.tsv` with just the header row. The baseline will be recorded after the first run.
6. **Confirm and go**: Confirm setup looks good, then kick off experimentation.

## Experimentation

Each experiment runs on Apple Silicon MPS. The training script runs for a **fixed time budget of 5 minutes** (wall clock training time, excluding startup/compilation). Launch it as:

```
KMP_DUPLICATE_LIB_OK=TRUE python train_trading.py > run.log 2>&1
```

**What you CAN do:**
- Modify `train_trading.py` — this is the only file you edit. Everything is fair game: model architecture, optimizer, hyperparameters, training loop, batch size, model size, output head, loss function, learning rate schedule.

**What you CANNOT do:**
- Modify `prepare_trading.py`. It is read-only. It contains the fixed evaluation metric (`val_neg_sharpe`), data loading, tokenizer, and training constants (time budget, sequence length, fee rate, etc).
- Introduce look-ahead bias. Features must only use data available at prediction time.
- Install new packages or add dependencies. Only use what is already available.
- Modify the evaluation harness. The `evaluate_trading_metric` function in `prepare_trading.py` is the ground truth.

**The goal is simple: get the lowest val_neg_sharpe** (i.e. highest Sharpe ratio on the held-out validation period, after deducting 2% taker fees). Since the time budget is fixed at 5 minutes, you don't need to worry about training time. Everything in `train_trading.py` is fair game.

**Key trading constraints to keep in mind:**
- The model predicts market direction (UP / DOWN / FLAT) on 5-minute Polymarket bars
- Sharpe is computed on Kelly-sized simulated returns with 2% taker fee already deducted
- A Sharpe of 0.0 means the model adds no value over random. Negative means it actively loses money.
- `val_accuracy` is a secondary metric — it will be low (market data is noisy) and is NOT what you optimize

**Simplicity criterion**: All else being equal, simpler is better. A small improvement that adds ugly complexity is not worth it. Removing code and getting equal or better results is a win. When evaluating whether to keep a change, weigh complexity cost against improvement magnitude. A 0.001 Sharpe improvement that adds 30 lines of hacky code? Probably not worth it. A 0.001 improvement from deleting code? Definitely keep.

**The first run**: Your very first run should always establish the baseline — run the training script as-is without any modifications.

## Output format

Once the script finishes it prints a summary like this:

```
---
val_neg_sharpe:   -1.072340
val_accuracy:     0.179700
training_seconds: 300.2
total_seconds:    318.4
peak_vram_mb:     2841.0
mfu_percent:      12.40
total_tokens_M:   5.6
num_steps:        1374
num_params_M:     5.6
depth:            12
```

Extract the key metrics from the log:

```
grep "^val_neg_sharpe:\|^val_accuracy:\|^peak_vram_mb:" run.log
```

Note: `val_neg_sharpe` is negative of Sharpe — **lower is better** (e.g. -1.07 beats -0.80).

## Logging results

When an experiment is done, log it to `results.tsv` (tab-separated, NOT comma-separated).

The TSV has a header row and 6 columns:

```
commit	val_neg_sharpe	val_accuracy	memory_gb	status	description
```

1. git commit hash (short, 7 chars)
2. val_neg_sharpe achieved (e.g. -1.072340) — use 0.000000 for crashes
3. val_accuracy (e.g. 0.179700) — use 0.000000 for crashes
4. peak memory in GB, round to .1f (divide peak_vram_mb by 1024) — use 0.0 for crashes
5. status: `keep`, `discard`, or `crash`
6. short description of what this experiment tried

Example:

```
commit	val_neg_sharpe	val_accuracy	memory_gb	status	description
a1b2c3d	-1.072340	0.179700	2.8	keep	baseline
b2c3d4e	-1.143200	0.192100	2.9	keep	increase LR to 0.004
c3d4e5f	-0.981000	0.175000	2.8	discard	switch to GeLU activation
d4e5f6g	0.000000	0.000000	0.0	crash	triple model width (OOM)
```

## The experiment loop

The experiment runs on a dedicated branch (e.g. `autoresearch/mar22-crypto`).

LOOP FOREVER:

1. Look at the git state: the current branch/commit we're on
2. Tune `train_trading.py` with an experimental idea by directly editing the code
3. `git commit`
4. Run the experiment: `KMP_DUPLICATE_LIB_OK=TRUE python train_trading.py > run.log 2>&1` (redirect everything — do NOT use tee or let output flood your context)
5. Read out the results: `grep "^val_neg_sharpe:\|^val_accuracy:\|^peak_vram_mb:" run.log`
6. If the grep output is empty, the run crashed. Run `tail -n 50 run.log` to read the Python stack trace and attempt a fix. If you cannot fix it after a few attempts, give up on that idea.
7. Record the results in `results.tsv`
8. If `val_neg_sharpe` improved (went more negative = higher Sharpe), **keep** the commit and advance
9. If `val_neg_sharpe` is equal or worse, `git reset --hard HEAD~1` to discard

**Timeout**: Each experiment should take ~5 minutes (+ a few seconds for startup and eval overhead). If a run exceeds 10 minutes, kill it and treat it as a failure (discard and revert).

**Crashes**: Use your judgment. If it is a simple fix (typo, missing import), fix and re-run. If the idea is fundamentally broken, log as `crash` and move on.

**Ideas to try** (roughly increasing risk order):
- Learning rate: try 2x, 0.5x current value
- Batch size / gradient accumulation steps
- Embedding dimension (smaller for faster iteration, larger for more capacity)
- Number of layers / heads
- Dropout (add or remove)
- Different activation functions (GELU, SiLU, ReLU)
- Positional encoding variants (learned vs RoPE)
- Loss function: cross-entropy vs label smoothing vs focal loss
- Output head: 3-class (BUY/HOLD/SELL) vs 2-class (UP/DOWN) vs regression
- Optimizer: AdamW only vs Muon for matrix params
- LR schedule: trapezoidal vs cosine vs constant
- Sequence length: shorter (faster, less context) vs longer (more history)
- Model size: fewer params but more steps vs more params but fewer steps
- Attention: full vs sliding window vs local+global hybrid

**NEVER STOP**: Once the experiment loop has begun, do NOT pause to ask the human if you should continue. The human might be asleep. You are autonomous. Run until manually interrupted. If you run out of ideas, re-read the in-scope files, try combining previous near-misses, or try more radical changes.

Each experiment takes ~5 minutes. You can run ~12/hour, ~100 overnight. The user wakes up to a `results.tsv` with 100 experiments and a best checkpoint in `models/`.
