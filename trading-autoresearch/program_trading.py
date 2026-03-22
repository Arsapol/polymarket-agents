"""
AUTORESEARCH — POLYMARKET TRADING SIGNAL DISCOVERY
====================================================
Agent instructions file. Import-safe: run python program_trading.py to print.

SETUP
-----
Install dependencies and prepare data before starting experiments:

    uv pip install torch tiktoken pyarrow numpy pandas requests
    python prepare_trading.py --num-markets 200

Data downloads to ~/.cache/trading-autoresearch/.
Training split = first 80% of shards by file order.
Validation split = last 20%. FIXED — do not modify prepare_trading.py.

OBJECTIVE
---------
Minimize val_neg_sharpe on the held-out validation split.

    val_neg_sharpe = -annualized_sharpe(kelly_weighted_strategy_returns)

  val_neg_sharpe = -1.0  =>  Sharpe 1.0  (excellent)
  val_neg_sharpe = -0.3  =>  Sharpe 0.3  (weak edge, still useful)
  val_neg_sharpe >= 0    =>  no positive expected value

Secondary metrics tracked:
  val_accuracy     fraction of correct UP/DOWN/FLAT direction calls
  val_kelly_frac   mean bet size (sanity: should stay < 0.5)

EXPERIMENTATION
---------------
Each run = 5 minutes wall clock training time.
Launch: uv run train_trading.py

WHAT YOU CAN MODIFY (train_trading.py only):
  - Model architecture: DEPTH, HEAD_DIM, ASPECT_RATIO, WINDOW_PATTERN
  - Optimizer: MATRIX_LR, EMBEDDING_LR, ADAM_BETAS, TOTAL_BATCH_SIZE
  - Loss function: direction CE, Kelly BCE, ranking loss, calibration reg
  - Output head: 3-class softmax vs regression vs probability calibration
  - Attention: sliding window patterns L / S / LS / LSS

WHAT YOU CANNOT MODIFY:
  - prepare_trading.py (read-only evaluation harness + data schema)
  - evaluate_trading_metric() function
  - No look-ahead: model sees x[:, :-1] only when predicting dir at T

THE EXPERIMENT LOOP
-------------------
1. Read previous result:
       grep "^val_neg_sharpe:" run.log | tail -1

2. Hypothesize ONE change to train_trading.py:
     HIGH leverage:   architecture (depth, head_dim)
     MEDIUM leverage: loss function variants
     LOW leverage:    hyperparameter tuning (lr, batch_size)

3. Run:
       uv run train_trading.py 2>&1 | tee run.log

4. Parse result:
       grep "^val_neg_sharpe:" run.log

5. Decision rule:
     KEEP if val_neg_sharpe improved (more negative = better)
     KEEP if complexity reduced with equal or better metric
     REVERT if val_neg_sharpe worsened by > 0.05

6. Log to results log and continue.

SEARCH DIRECTIONS
-----------------
Architecture (try in order):
  1. Baseline  DEPTH=6  ASPECT_RATIO=64  HEAD_DIM=64  WINDOW="L"
  2. Deeper    DEPTH=12 ASPECT_RATIO=32
  3. Sliding   WINDOW="LS"
  4. Tiny+fast DEPTH=4  ASPECT_RATIO=32
  5. MQA       n_kv_head=1

Loss function:
  1. Direction CE   (default) cross_entropy on UP/DOWN/FLAT
  2. Kelly BCE      binary CE with target = 2*P(UP) - 1
  3. Ranking loss   UP > FLAT > DOWN pair margin=0.1
  4. Calibration    add ||logits_softmax - empirical_freq||^2

Token packing (modify in train_trading.py, not prepare_trading.py):
  1. Default    [BOS, price_tok, vol_tok, dir_tok, SEP]
  2. +momentum  [BOS, price_tok, vol_tok, ret5_tok, dir_tok, SEP]
  3. +spread    [BOS, price_tok, vol_tok, spread_tok, dir_tok, SEP]

Optimizer:
  1. Baseline MuonAdamW
  2. Higher matrix LR MATRIX_LR=0.05
  3. Longer warmup WARMUP_RATIO=0.2

OUTPUT FORMAT
-------------
Script prints on completion:

    ---
    val_neg_sharpe:    -0.423100
    val_accuracy:      0.541200
    val_kelly_frac:    0.182300
    training_seconds:  300.1
    total_seconds:     318.4
    total_tokens_M:    204.8
    num_steps:         801
    num_params_M:      12.3
    depth:             6

SIMPLICITY CRITERION
--------------------
Simpler is always better all else equal:
  - 0.01 Sharpe gain from deleting code -> always keep
  - 0.01 Sharpe gain from 30 extra hacky lines -> borderline
  - Equal Sharpe at half parameters -> keep (faster live inference)
  - Target: <10ms inference on Apple Silicon M-series for 512 tokens
  - Hard limit: models above 50M params too slow for live trading

INTEGRATION
-----------
Best checkpoints: models/ckpt_sharpe{SHARPE:.3f}.pt
Contains: model_state, config (GPTConfig dict), metrics, hyperparams

Load for inference:
    ckpt = torch.load("models/ckpt_sharpe1.234.pt")
    model = GPT(GPTConfig(**ckpt["config"]))
    model.load_state_dict(ckpt["model_state"])
    model.eval()
    logits = model(token_sequence)  # (1, VOCAB_SIZE)
    direction = logits.argmax().item()  # 151=UP 152=DOWN 153=FLAT
"""

if __name__ == "__main__":
    print(__doc__)
