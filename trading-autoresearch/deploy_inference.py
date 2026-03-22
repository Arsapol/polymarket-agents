"""
deploy_inference.py — Live inference adapter for the best autoresearch checkpoint.

Loads the best trading signal model found by overnight autoresearch and exposes
a predict(market_state) -> {"signal": "BUY"|"HOLD"|"SELL", "confidence": float}
interface for the Polymarket trading bot.

Latency target: <10ms on Apple Silicon M-series for a single 512-token sequence.

Usage (standalone test):
    python deploy_inference.py --checkpoint models/ckpt_sharpe1.234.pt

Usage (import):
    from deploy_inference import TradingSignalModel
    model = TradingSignalModel.from_checkpoint("models/ckpt_sharpe1.234.pt")
    signal = model.predict(market_bars)
"""

import asyncio
import threading
import time
from dataclasses import dataclass
from functools import partial

import numpy as np
import torch
from prepare_trading import (
    MAX_SEQ_LEN,
    PRICE_BINS,
    SPECIAL_TOKENS,
    VOL_BINS,
    Bar,
    engineer_features,
    rows_to_token_sequence,
)
from train_trading import GPT, GPTConfig


def engineer_features_inference(bars: list[Bar]):
    """Like engineer_features but keeps the last row (no forward label needed at inference time)."""
    # engineer_features drops the last row because it has no forward label.
    # At inference time we want to predict FOR the last bar, so we re-add it
    # by running on bars[:-1] to get labels for all but the last, then append
    # the last bar's features without a label column.
    # Simplest correct approach: call with one extra bar so the last bar we care
    # about becomes the second-to-last (which is kept by engineer_features).
    # However that requires an extra bar we may not have.  Instead we run
    # engineer_features on the full list and restore the last row by running
    # it on bars with a sentinel appended, then taking rows[-1].
    sentinel = Bar(
        timestamp=bars[-1].timestamp + 1,
        market_id=bars[-1].market_id,
        yes_price=bars[-1].yes_price,
        yes_open=bars[-1].yes_open,
        yes_high=bars[-1].yes_high,
        yes_low=bars[-1].yes_low,
        volume_usd=bars[-1].volume_usd,
        spread=bars[-1].spread,
    )
    rows_with_sentinel = engineer_features(bars + [sentinel])
    # rows_with_sentinel[-1] corresponds to bars[-1] (last real bar)
    return rows_with_sentinel


# ---------------------------------------------------------------------------
# Signal constants
# ---------------------------------------------------------------------------

UP_TOKEN   = PRICE_BINS + VOL_BINS      # 151
DOWN_TOKEN = PRICE_BINS + VOL_BINS + 1  # 152
FLAT_TOKEN = PRICE_BINS + VOL_BINS + 2  # 153

TOKEN_TO_SIGNAL = {
    UP_TOKEN:   "BUY",
    DOWN_TOKEN: "SELL",
    FLAT_TOKEN: "HOLD",
}


@dataclass
class TradingSignal:
    signal:       str         # "BUY" | "SELL" | "HOLD"
    confidence:   float       # max softmax prob over UP/DOWN/FLAT
    kelly_size:   float       # Kelly fraction: 2 * confidence - 1 (clipped to [0, 1])
    logits_up:    float       # raw logit for UP
    logits_down:  float       # raw logit for DOWN
    logits_flat:  float       # raw logit for FLAT
    latency_ms:   float       # inference wall time


class TradingSignalModel:
    """
    Thin wrapper around a trained GPT checkpoint for live inference.

    Thread safety: NOT thread-safe. Create one instance per thread/process.
    Inference is synchronous; integrate with asyncio via run_in_executor.
    """

    def __init__(self, model: GPT, device: torch.device):
        self.model  = model
        self.device = device
        self._lock  = threading.Lock()
        self.model.eval()

    @classmethod
    def from_checkpoint(cls, path: str) -> "TradingSignalModel":
        """Load best checkpoint produced by train_trading.py."""
        device = torch.device("mps" if torch.backends.mps.is_available() else "cpu")
        ckpt   = torch.load(path, map_location=device, weights_only=True)

        config = GPTConfig(**ckpt["config"])
        model  = GPT(config)
        model.load_state_dict(ckpt["model_state"])
        model.to(device)
        model.eval()

        metrics = ckpt.get("metrics", {})
        print(f"Loaded checkpoint: {path}")
        print(f"  Sharpe (val): {-metrics.get('val_neg_sharpe', float('nan')):.3f}")
        print(f"  Accuracy:     {metrics.get('val_accuracy', float('nan')):.3f}")
        print(f"  Params:       {model.num_params()/1e6:.1f}M")
        return cls(model, device)

    def predict(self, bars: list[Bar]) -> TradingSignal:
        """
        Given a list of recent Bar objects (chronological order),
        return a TradingSignal for the next bar.

        Minimum 5 bars required (for feature engineering).
        Uses the most recent MAX_SEQ_LEN tokens, truncating older history.
        """
        if len(bars) < 5:
            raise ValueError(f"Need at least 5 bars, got {len(bars)}")

        t0 = time.perf_counter()

        # Feature engineering + tokenization
        # Use inference variant that preserves the last bar (no forward label needed)
        rows   = engineer_features_inference(bars)
        tokens = rows_to_token_sequence(rows)

        # Truncate to last MAX_SEQ_LEN tokens
        if len(tokens) > MAX_SEQ_LEN:
            tokens = tokens[-MAX_SEQ_LEN:]

        # Pad to MAX_SEQ_LEN if needed
        pad = SPECIAL_TOKENS["PAD"]
        if len(tokens) < MAX_SEQ_LEN:
            tokens = [pad] * (MAX_SEQ_LEN - len(tokens)) + tokens

        x = torch.tensor(tokens, dtype=torch.long, device=self.device).unsqueeze(0)

        # Forward pass (lock protects non-thread-safe model state)
        with self._lock, torch.no_grad():
            logits = self.model(x)  # (1, VOCAB_SIZE)

        # Extract direction logits
        direction_logits = logits[0, [UP_TOKEN, DOWN_TOKEN, FLAT_TOKEN]]
        direction_probs  = torch.softmax(direction_logits, dim=0)

        best_idx  = int(direction_probs.argmax().item())
        best_tok  = [UP_TOKEN, DOWN_TOKEN, FLAT_TOKEN][best_idx]
        confidence = direction_probs[int(best_idx)].item()
        kelly_size = max(0.0, min(1.0, 2 * confidence - 1))

        latency_ms = (time.perf_counter() - t0) * 1000

        return TradingSignal(
            signal      = TOKEN_TO_SIGNAL[best_tok],
            confidence  = confidence,
            kelly_size  = kelly_size,
            logits_up   = direction_logits[0].item(),
            logits_down = direction_logits[1].item(),
            logits_flat = direction_logits[2].item(),
            latency_ms  = latency_ms,
        )

    def warmup(self, n: int = 3):
        """
        Run n dummy inferences to warm up MPS/JIT compilation.
        Call once after loading before going live.
        """
        dummy_bars = [
            Bar(
                timestamp=1_700_000_000 + i * 300,
                market_id="warmup",
                yes_price=0.5,
                yes_open=0.5, yes_high=0.52, yes_low=0.48,
                volume_usd=1000.0, spread=0.01,
            )
            for i in range(20)
        ]
        for _ in range(n):
            self.predict(dummy_bars)
        print(f"Warmup complete ({n} passes)")


# ---------------------------------------------------------------------------
# FastAPI server (optional — for serving the model over HTTP)
# ---------------------------------------------------------------------------

def create_app(checkpoint_path: str):
    """
    Create a FastAPI app serving the trading signal model.

    Mount with: uvicorn deploy_inference:app --host 0.0.0.0 --port 8765

    POST /predict
    Body: {"bars": [{"timestamp": int, "market_id": str, "yes_price": float,
                     "yes_open": float, "yes_high": float, "yes_low": float,
                     "volume_usd": float, "spread": float}, ...]}
    Response: {"signal": "BUY"|"SELL"|"HOLD", "confidence": float,
               "kelly_size": float, "latency_ms": float}
    """
    try:
        from fastapi import FastAPI
        from pydantic import BaseModel
    except ImportError as e:
        raise ImportError("FastAPI not installed. Run: uv pip install fastapi uvicorn") from e

    app   = FastAPI(title="Polymarket Trading Signal", version="1.0")
    signal_model = TradingSignalModel.from_checkpoint(checkpoint_path)
    signal_model.warmup()

    class BarInput(BaseModel):
        timestamp:  int
        market_id:  str
        yes_price:  float
        yes_open:   float
        yes_high:   float
        yes_low:    float
        volume_usd: float
        spread:     float

    class PredictRequest(BaseModel):
        bars: list[BarInput]

    @app.post("/predict")
    async def predict_endpoint(req: PredictRequest):
        bars = [
            Bar(
                timestamp=b.timestamp, market_id=b.market_id,
                yes_price=b.yes_price, yes_open=b.yes_open,
                yes_high=b.yes_high, yes_low=b.yes_low,
                volume_usd=b.volume_usd, spread=b.spread,
            )
            for b in req.bars
        ]
        loop = asyncio.get_event_loop()
        result = await loop.run_in_executor(None, signal_model.predict, bars)
        return {
            "signal":     result.signal,
            "confidence": result.confidence,
            "kelly_size": result.kelly_size,
            "latency_ms": result.latency_ms,
        }

    @app.get("/health")
    def health():
        return {"status": "ok"}

    return app


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------

if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description="Test trading signal inference")
    parser.add_argument("--checkpoint", required=True, help="Path to .pt checkpoint")
    parser.add_argument("--serve", action="store_true", help="Launch FastAPI server")
    parser.add_argument("--port", type=int, default=8765)
    args = parser.parse_args()

    if args.serve:
        import uvicorn
        app = create_app(args.checkpoint)
        uvicorn.run(app, host="0.0.0.0", port=args.port)
    else:
        # Latency benchmark
        model = TradingSignalModel.from_checkpoint(args.checkpoint)
        model.warmup()

        test_bars = [
            Bar(
                timestamp=1_700_000_000 + i * 300,
                market_id="test-market",
                yes_price=0.4 + 0.01 * (i % 20),
                yes_open=0.4, yes_high=0.45, yes_low=0.38,
                volume_usd=500.0 + 50 * (i % 10), spread=0.02,
            )
            for i in range(100)
        ]

        print("\n--- Inference latency benchmark (100 bars) ---")
        latencies = []
        for _ in range(20):
            sig = model.predict(test_bars)
            latencies.append(sig.latency_ms)

        latencies_np = np.array(latencies)
        print(f"  Signal:      {sig.signal}")
        print(f"  Confidence:  {sig.confidence:.3f}")
        print(f"  Kelly size:  {sig.kelly_size:.3f}")
        print(f"  Latency p50: {np.percentile(latencies_np, 50):.2f}ms")
        print(f"  Latency p95: {np.percentile(latencies_np, 95):.2f}ms")
        print(f"  Latency p99: {np.percentile(latencies_np, 99):.2f}ms")
