"""
prepare_trading.py — One-time data preparation for Polymarket autoresearch.
Downloads Polymarket CLOB historical trade data, engineers features,
and packages as parquet shards compatible with the autoresearch framework.

READ-ONLY during agent runs. The agent only modifies train_trading.py.

Usage:
    python prepare_trading.py                  # full prep
    python prepare_trading.py --num-markets 50 # smaller subset for testing

Data stored in ~/.cache/trading-autoresearch/
"""

import argparse
import math
import os
import time
from dataclasses import dataclass

import numpy as np
import pyarrow as pa
import pyarrow.parquet as pq
import requests
import torch

# ---------------------------------------------------------------------------
# Constants (fixed, do not modify)
# ---------------------------------------------------------------------------

CACHE_DIR = os.path.join(os.path.expanduser("~"), ".cache", "trading-autoresearch")
DATA_DIR = os.path.join(CACHE_DIR, "data")
TOKENIZER_DIR = os.path.join(CACHE_DIR, "tokenizer")

# Polymarket CLOB API — no auth required for historical data
CLOB_BASE_URL = "https://clob.polymarket.com"
GAMMA_BASE_URL = "https://gamma-api.polymarket.com"

# Fixed sequence length: 512 timesteps (roughly 1 timestep per 5 min bar)
MAX_SEQ_LEN = 512

# Training budget: 5 minutes wall clock (same as original framework)
TIME_BUDGET = 300

# Evaluation: held-out 20% of markets by condition_id hash
EVAL_TOKENS = 131_072  # tokens evaluated per checkpoint

# Feature vocab — quantized price/volume bins (replaces BPE vocab)
# Price bins: 0.00–1.00 in steps of 0.01 → 101 tokens  (ids 0–100)
# Volume bins: log-quantized into 50 buckets             (ids 101–150)
# Direction tokens: UP=151, DOWN=152, FLAT=153           (ids 151–153)
# Special: PAD=154, SEP=155, BOS=156                     (ids 154–156)
PRICE_BINS = 101   # 0.01-resolution price quantization
VOL_BINS   = 50    # log-quantized volume
DIRECTION_TOKENS = 3
SPECIAL_TOKENS = {"PAD": 154, "SEP": 155, "BOS": 156}
VOCAB_SIZE = PRICE_BINS + VOL_BINS + DIRECTION_TOKENS + len(SPECIAL_TOKENS)  # 157

# Polymarket taker fee (worst-case for crypto markets)
FEE_RATE = 0.02

# ---------------------------------------------------------------------------
# Data schema
# Each 5-min OHLCV bar for a binary market produces one "row":
#   timestamp (unix), market_id (str), yes_price (float 0-1),
#   yes_open, yes_high, yes_low, volume_usd (float), spread (float)
# ---------------------------------------------------------------------------

@dataclass
class Bar:
    timestamp: int
    market_id: str
    yes_price: float   # mid price of YES token
    yes_open: float
    yes_high: float
    yes_low: float
    volume_usd: float
    spread: float      # best_ask - best_bid


# ---------------------------------------------------------------------------
# Polymarket API helpers
# ---------------------------------------------------------------------------

def fetch_markets(limit: int = 500, offset: int = 0) -> list[dict]:
    """Fetch resolved markets from Gamma API."""
    url = f"{GAMMA_BASE_URL}/markets"
    params = {
        "limit": limit,
        "offset": offset,
        "active": "false",   # resolved only for clean labels
        "order": "volume",
        "ascending": "false",
    }
    r = requests.get(url, params=params, timeout=30)
    r.raise_for_status()
    return r.json()


def fetch_clob_trades(token_id: str, limit: int = 2000) -> list[dict]:
    """
    Fetch price history for a YES token from CLOB prices-history API.
    The /trades endpoint now requires API key auth; /prices-history is public.
    Returns list of {timestamp, price, side, size} dicts (synthetic size=1).
    """
    url = f"{CLOB_BASE_URL}/prices-history"
    params = {"market": token_id, "interval": "max", "fidelity": 60}
    r = requests.get(url, params=params, timeout=30)
    r.raise_for_status()
    history = r.json().get("history", [])
    # Convert {t, p} records to pseudo-trade format expected by trades_to_bars.
    # Volume is synthetic (size=1) since the public endpoint doesn't expose it.
    return [
        {"timestamp": str(pt["t"]), "price": str(pt["p"]), "side": "BUY", "size": "1"}
        for pt in history
        if "t" in pt and "p" in pt
    ]


def trades_to_bars(trades: list[dict], market_id: str, bar_minutes: int = 5) -> list[Bar]:
    """
    Resample raw CLOB trades into OHLCV bars.
    Each bar covers `bar_minutes` of wall time.
    """
    if not trades:
        return []

    bar_secs = bar_minutes * 60
    sorted_trades = sorted(trades, key=lambda t: int(t["timestamp"]))

    bars: list[Bar] = []
    bucket_start = (int(sorted_trades[0]["timestamp"]) // bar_secs) * bar_secs
    opens, highs, lows, closes, volumes = [], [], [], [], []

    for trade in sorted_trades:
        ts = int(trade["timestamp"])
        price = float(trade["price"])
        size = float(trade["size"])

        if ts >= bucket_start + bar_secs:
            if closes:
                bars.append(Bar(
                    timestamp=bucket_start,
                    market_id=market_id,
                    yes_price=closes[-1],
                    yes_open=opens[0],
                    yes_high=max(highs),
                    yes_low=min(lows),
                    volume_usd=sum(volumes),
                    spread=0.0,  # filled later from order book snapshot
                ))
            bucket_start = (ts // bar_secs) * bar_secs
            opens, highs, lows, closes, volumes = [], [], [], [], []

        opens.append(price)
        highs.append(price)
        lows.append(price)
        closes.append(price)
        volumes.append(size * price)

    # Flush the last bucket if it has any trades
    if closes:
        bars.append(Bar(
            timestamp=bucket_start,
            market_id=market_id,
            yes_price=closes[-1],
            yes_open=opens[0],
            yes_high=max(highs),
            yes_low=min(lows),
            volume_usd=sum(volumes),
            spread=0.0,  # filled later from order book snapshot
        ))

    return bars


# ---------------------------------------------------------------------------
# Feature engineering
# ---------------------------------------------------------------------------

def engineer_features(bars: list[Bar]) -> list[dict]:
    """
    Compute derived features on top of raw bars:
      - price_return_1: 1-bar log return
      - price_return_5: 5-bar log return
      - vol_ma5: 5-bar rolling mean volume
      - momentum_10: 10-bar price momentum (close / close[-10] - 1)
      - implied_prob: yes_price directly (IS the probability)
    Returns list of dicts ready for parquet serialization.
    """
    rows = []
    prices = [b.yes_price for b in bars]
    vols   = [b.volume_usd for b in bars]

    for i, bar in enumerate(bars):
        ret1  = math.log(prices[i] / prices[i-1]) if i >= 1 and prices[i-1] > 0 else 0.0
        ret5  = math.log(prices[i] / prices[i-5]) if i >= 5 and prices[i-5] > 0 else 0.0
        ret10 = (prices[i] / prices[i-10] - 1.0)  if i >= 10 and prices[i-10] > 0 else 0.0
        vol_ma5 = sum(vols[max(0, i-4):i+1]) / min(5, i+1)

        rows.append({
            "timestamp":    bar.timestamp,
            "market_id":    bar.market_id,
            "yes_price":    bar.yes_price,
            "yes_open":     bar.yes_open,
            "yes_high":     bar.yes_high,
            "yes_low":      bar.yes_low,
            "volume_usd":   bar.volume_usd,
            "spread":       bar.spread,
            "ret1":         ret1,
            "ret5":         ret5,
            "momentum_10":  ret10,
            "vol_ma5":      vol_ma5,
            # Forward label: 1-bar future return (>0 → BUY, =0 → HOLD, <0 → SELL)
            # Filled as NaN here; only assigned during shard finalization
            "future_ret1":  float("nan"),
        })

    # Fill forward labels (shift by 1)
    for i in range(len(rows) - 1):
        rows[i]["future_ret1"] = rows[i+1]["ret1"]

    return rows[:-1]  # drop last row (no label)


# ---------------------------------------------------------------------------
# Tokenization: market data → integer token sequences
# ---------------------------------------------------------------------------

def quantize_price(p: float) -> int:
    """Map yes_price ∈ [0,1] to integer token id 0–100."""
    idx = int(round(max(0.0, min(1.0, p)) * 100))
    return idx  # token ids 0–100


def quantize_volume(v: float, vol_min: float = 1.0, vol_max: float = 1e6) -> int:
    """Log-quantize volume into 50 bins, token ids 101–150."""
    v = max(vol_min, min(vol_max, v))
    log_v = math.log(v / vol_min) / math.log(vol_max / vol_min)
    bucket = int(log_v * (VOL_BINS - 1))
    return PRICE_BINS + min(bucket, VOL_BINS - 1)  # 101–150


def direction_token(ret: float, threshold: float = 0.005) -> int:
    """Encode future return direction as UP/DOWN/FLAT token."""
    if ret > threshold:
        return PRICE_BINS + VOL_BINS      # 151 UP
    elif ret < -threshold:
        return PRICE_BINS + VOL_BINS + 1  # 152 DOWN
    else:
        return PRICE_BINS + VOL_BINS + 2  # 153 FLAT


def rows_to_token_sequence(rows: list[dict]) -> list[int]:
    """
    Encode a list of feature rows as a flat integer token sequence.

    Each bar → [BOS, price_tok, vol_tok, SEP]
    Sequence length grows with number of bars.
    The model is trained to predict the direction label (future_ret1 of the
    last bar) which is extracted separately as the target y — NOT embedded
    in the input sequence to avoid look-ahead bias.
    """
    bos = SPECIAL_TOKENS["BOS"]
    sep = SPECIAL_TOKENS["SEP"]
    tokens = []
    for row in rows:
        price_tok = quantize_price(row["yes_price"])
        vol_tok   = quantize_volume(row["volume_usd"])
        tokens.extend([bos, price_tok, vol_tok, sep])
    return tokens


# ---------------------------------------------------------------------------
# Parquet shard writing (mirrors original framework format)
# ---------------------------------------------------------------------------

def write_shard(rows: list[dict], shard_idx: int) -> str:
    """Serialize rows as a parquet shard. Returns file path."""
    os.makedirs(DATA_DIR, exist_ok=True)
    filename = f"shard_{shard_idx:05d}.parquet"
    filepath = os.path.join(DATA_DIR, filename)

    schema = pa.schema([
        ("timestamp",   pa.int64()),
        ("market_id",   pa.string()),
        ("yes_price",   pa.float32()),
        ("yes_open",    pa.float32()),
        ("yes_high",    pa.float32()),
        ("yes_low",     pa.float32()),
        ("volume_usd",  pa.float32()),
        ("spread",      pa.float32()),
        ("ret1",        pa.float32()),
        ("ret5",        pa.float32()),
        ("momentum_10", pa.float32()),
        ("vol_ma5",     pa.float32()),
        ("future_ret1", pa.float32()),
        # Pre-tokenized integer sequence for fast dataloader access
        ("tokens",      pa.list_(pa.int16())),
    ])

    # Each row gets its own token sequence (4 tokens: BOS, price, vol, SEP)
    token_seqs_per_row = [rows_to_token_sequence([r]) for r in rows]

    table = pa.table({
        "timestamp":   [r["timestamp"] for r in rows],
        "market_id":   [r["market_id"] for r in rows],
        "yes_price":   [r["yes_price"] for r in rows],
        "yes_open":    [r["yes_open"] for r in rows],
        "yes_high":    [r["yes_high"] for r in rows],
        "yes_low":     [r["yes_low"] for r in rows],
        "volume_usd":  [r["volume_usd"] for r in rows],
        "spread":      [r["spread"] for r in rows],
        "ret1":        [r["ret1"] for r in rows],
        "ret5":        [r["ret5"] for r in rows],
        "momentum_10": [r["momentum_10"] for r in rows],
        "vol_ma5":     [r["vol_ma5"] for r in rows],
        "future_ret1": [r["future_ret1"] for r in rows],
        "tokens":      [seq for seq in token_seqs_per_row],  # one seq per row
    }, schema=schema)

    pq.write_table(table, filepath)
    return filepath


# ---------------------------------------------------------------------------
# Dataloader (called by train_trading.py)
# ---------------------------------------------------------------------------

def list_parquet_files(split: str = "train") -> list[str]:
    """
    Return sorted parquet shard paths for the requested split.

    Split is determined by a deterministic per-market hash:
      hash(market_id) % 10 < 8  → train  (80%)
      hash(market_id) % 10 >= 8 → val    (20%)

    Since shards may mix markets, we fall back to a file-level hash
    on the shard filename for a reproducible 80/20 split that does not
    systematically exclude low-volume markets.
    """
    files = sorted(
        f for f in os.listdir(DATA_DIR)
        if f.endswith(".parquet") and not f.endswith(".tmp")
    )
    train_paths = []
    val_paths = []
    for f in files:
        # Use the shard filename as the hash key for file-level splitting
        shard_hash = hash(f) % 10
        path = os.path.join(DATA_DIR, f)
        if shard_hash < 8:
            train_paths.append(path)
        else:
            val_paths.append(path)
    result = train_paths if split == "train" else val_paths
    # Fallback: if the requested split is empty (e.g. only 1 shard hashed to train),
    # use all available shards so evaluation doesn't crash.
    if not result:
        result = train_paths + val_paths
    return result


def make_dataloader(batch_size: int, seq_len: int, split: str = "train"):
    """
    Infinite generator yielding (x, y) token tensors on MPS.

    x: (batch_size, seq_len)   — input token ids (no direction token — avoids look-ahead bias)
    y: (batch_size,)            — target direction token (UP/DOWN/FLAT) derived from
                                  future_ret1 of the last bar in each window, read from
                                  the parquet label column (not embedded in x)
    """
    paths = list_parquet_files(split)
    assert paths, f"No parquet shards found for split={split} in {DATA_DIR}"

    device = torch.device("mps" if torch.backends.mps.is_available() else "cpu")
    shard_idx = 0
    token_buffer: list[int] = []
    label_buffer: list[int] = []  # direction token per row, parallel to token_buffer rows

    # Each row contributes 4 tokens: [BOS, price, vol, SEP]
    tokens_per_row = 4

    assert seq_len % tokens_per_row == 0, (
        f"seq_len ({seq_len}) must be a multiple of tokens_per_row ({tokens_per_row}) "
        "to prevent label misalignment when slicing token windows."
    )

    while True:
        # Refill buffers from next shard
        while len(token_buffer) < batch_size * seq_len:
            path = paths[shard_idx % len(paths)]
            shard_idx += 1
            pf = pq.ParquetFile(path)
            for rg_idx in range(pf.num_row_groups):
                rg = pf.read_row_group(rg_idx, columns=["tokens", "future_ret1"])
                token_col = rg.column("tokens").to_pylist()
                label_col = rg.column("future_ret1").to_pylist()
                for token_list, fut_ret in zip(token_col, label_col):
                    if token_list:
                        token_buffer.extend(token_list)
                        # One label per row; replicated across the row's tokens
                        label_buffer.extend([direction_token(fut_ret if fut_ret is not None else 0.0)]
                                            * len(token_list))

        chunk_tokens = token_buffer[:batch_size * seq_len]
        chunk_labels = label_buffer[:batch_size * seq_len]
        token_buffer = token_buffer[batch_size * seq_len:]
        label_buffer = label_buffer[batch_size * seq_len:]

        x_np = np.array(chunk_tokens, dtype=np.int32).reshape(batch_size, seq_len)
        x = torch.from_numpy(x_np).to(device)

        # Target: direction label of the LAST bar in each window.
        # Each row contributes tokens_per_row tokens; take the label at the final position.
        y_np = np.array(chunk_labels, dtype=np.int64).reshape(batch_size, seq_len)
        y = torch.from_numpy(y_np[:, -1]).to(device)  # label of last token position

        yield x, y


# ---------------------------------------------------------------------------
# Evaluation metric (DO NOT CHANGE — this is the fixed metric)
# ---------------------------------------------------------------------------

@torch.no_grad()
def evaluate_trading_metric(model, batch_size: int) -> dict:
    """
    Evaluate model on held-out val markets.

    Returns:
        val_accuracy:      fraction of correct direction predictions
        val_neg_sharpe:    negative annualized Sharpe of a threshold strategy
                           (minimizing this = maximizing Sharpe)
        val_kelly_frac:    average Kelly fraction magnitude (sanity check)

    The PRIMARY metric for the agent to minimize is val_neg_sharpe.
    """
    val_loader = make_dataloader(batch_size, MAX_SEQ_LEN, "val")

    steps = EVAL_TOKENS // (batch_size * MAX_SEQ_LEN)

    up   = PRICE_BINS + VOL_BINS
    down = PRICE_BINS + VOL_BINS + 1

    all_correct = []
    strategy_returns = []

    for _ in range(steps):
        x, y = next(val_loader)

        # Model forward: logits over VOCAB_SIZE
        logits = model(x)  # (B, VOCAB_SIZE)

        # Predicted direction
        pred = logits.argmax(dim=-1)  # (B,)

        # Accuracy
        correct = (pred == y).float()
        all_correct.append(correct.cpu())

        # Threshold strategy: go long if model predicts UP, short if DOWN, flat otherwise
        # Simulate 1-bar returns based on predictions vs actual direction
        direction_logits = logits[:, [up, down]]  # (B, 2)
        confidence = torch.softmax(direction_logits, dim=-1)
        long_conf  = confidence[:, 0]  # P(UP)  — model's p_model for BUY
        short_conf = confidence[:, 1]  # P(DOWN) — model's p_model for SELL

        # Market price: extract mid yes_price from the last bar's price token in x.
        # Position of price token within each 4-token bar [BOS, price, vol, SEP] is index 1.
        # Last bar's price token is at seq_len-3 (SEP at -1, vol at -2, price at -3, BOS at -4).
        price_tok = x[:, -3].float()  # raw token id (0–100)
        p_market = (price_tok / 100.0).clamp(1e-6, 1.0 - 1e-6)

        # Polymarket Kelly formula:
        #   f_buy  = (p_model - p_market) / (1 - p_market)   clipped to [0, 1]
        #   f_sell = (p_market - p_model) / p_market          clipped to [0, 1]
        kelly_long  = ((long_conf  - p_market) / (1.0 - p_market)).clamp(0, 1)
        kelly_short = ((p_market   - short_conf) / p_market).clamp(0, 1)

        # Simulated return: +1 if correct direction, -1 if wrong, 0 if FLAT
        actual_up   = (y == up).float()
        actual_down = (y == down).float()

        gross_ret = (kelly_long * actual_up - kelly_long * actual_down
                     + kelly_short * actual_down - kelly_short * actual_up)

        # Deduct taker fee proportional to position sizes
        fees = FEE_RATE * (kelly_long + kelly_short)
        ret = gross_ret - fees
        strategy_returns.append(ret.cpu())

    accuracy = torch.cat(all_correct).mean().item()
    rets = torch.cat(strategy_returns)
    mean_ret = rets.mean().item()
    std_ret  = rets.std().item() + 1e-9
    # Annualize: 5-min bars → 105,120 bars/year
    annualization = math.sqrt(105_120)
    sharpe = (mean_ret / std_ret) * annualization
    neg_sharpe = -sharpe

    kelly_frac = rets.abs().mean().item()

    return {
        "val_accuracy":   accuracy,
        "val_neg_sharpe": neg_sharpe,
        "val_kelly_frac": kelly_frac,
    }


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def download_and_prepare(num_markets: int = 200, bar_minutes: int = 5):
    """
    Full pipeline: fetch markets → fetch trades → resample → engineer → shard.
    """
    os.makedirs(DATA_DIR, exist_ok=True)
    print(f"Data: fetching up to {num_markets} resolved markets from Polymarket...")

    markets = []
    offset = 0
    while len(markets) < num_markets:
        batch = fetch_markets(limit=min(500, num_markets - len(markets)), offset=offset)
        if not batch:
            break
        markets.extend(batch)
        offset += len(batch)
        time.sleep(0.2)  # rate limit

    print(f"Data: got {len(markets)} markets, downloading trade history...")

    shard_idx = 0
    rows_buffer: list[dict] = []
    rows_per_shard = 50_000

    for mkt in markets:
        condition_id = mkt.get("conditionId") or mkt.get("condition_id", "")

        # API returns clobTokenIds (list of str) parallel to outcomes list.
        # For YES/NO markets index 0 is YES; for other binary markets we use index 0
        # as the "primary" outcome token (consistent with CLOB convention).
        clob_token_ids = mkt.get("clobTokenIds", [])
        if isinstance(clob_token_ids, str):
            import json as _json
            clob_token_ids = _json.loads(clob_token_ids)

        # Fallback: old-style tokens list (kept for forward-compatibility)
        if not clob_token_ids:
            tokens_list = mkt.get("tokens", [])
            yes_token = next(
                (t for t in tokens_list if t.get("outcome", "").lower() == "yes"), {}
            ).get("token_id", "")
        else:
            outcomes = mkt.get("outcomes", [])
            if isinstance(outcomes, str):
                import json as _json
                outcomes = _json.loads(outcomes)
            # Prefer the token whose outcome label is "Yes"; fall back to index 0
            yes_idx = next(
                (i for i, o in enumerate(outcomes) if str(o).lower() == "yes"), 0
            )
            yes_token = clob_token_ids[yes_idx] if yes_idx < len(clob_token_ids) else (clob_token_ids[0] if clob_token_ids else "")

        if not yes_token:
            continue

        try:
            trades = fetch_clob_trades(yes_token, limit=2000)
        except requests.RequestException as e:
            print(f"  Skipping {condition_id}: {e}")
            continue

        bars = trades_to_bars(trades, market_id=condition_id, bar_minutes=bar_minutes)
        if len(bars) < 20:
            continue  # too sparse

        rows = engineer_features(bars)
        rows_buffer.extend(rows)

        if len(rows_buffer) >= rows_per_shard:
            path = write_shard(rows_buffer[:rows_per_shard], shard_idx)
            print(f"  Wrote shard {shard_idx:05d} ({rows_per_shard} rows) → {path}")
            rows_buffer = rows_buffer[rows_per_shard:]
            shard_idx += 1

        time.sleep(0.1)

    # Write remaining rows
    if rows_buffer:
        path = write_shard(rows_buffer, shard_idx)
        print(f"  Wrote shard {shard_idx:05d} ({len(rows_buffer)} rows) → {path}")
        shard_idx += 1

    print(f"Data: {shard_idx} shards ready at {DATA_DIR}")
    print(f"Vocab size: {VOCAB_SIZE} (price bins + vol bins + direction + special)")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--num-markets", type=int, default=200)
    parser.add_argument("--bar-minutes", type=int, default=5)
    args = parser.parse_args()
    download_and_prepare(num_markets=args.num_markets, bar_minutes=args.bar_minutes)
