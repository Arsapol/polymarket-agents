"""
train_trading.py — Autoresearch training script for Polymarket signal discovery.
Single-GPU (Apple Silicon MPS), single-file. Agent modifies this file only.

Architecture: GPT with RoPE + MQA + sliding window attention (reused from original).
Output head: VOCAB_SIZE logits → direction classification (UP/DOWN/FLAT).
Loss: cross-entropy on direction token prediction.
Metric: val_neg_sharpe (minimize = maximize annualized Sharpe).

Usage: uv run train_trading.py
"""

import os

os.environ["PYTORCH_ALLOC_CONF"] = "expandable_segments:True"

import contextlib
import math
import sys
import time
from dataclasses import asdict, dataclass

import torch
import torch.nn as nn
import torch.nn.functional as F
from prepare_trading import (
    MAX_SEQ_LEN,
    TIME_BUDGET,
    VOCAB_SIZE,
    evaluate_trading_metric,
    make_dataloader,
)


def verify_macos_env():
    if sys.platform != "darwin":
        raise RuntimeError(f"Requires macOS with Metal. Platform: {sys.platform}")
    if not torch.backends.mps.is_available():
        raise RuntimeError("MPS not available. Requires Apple Silicon PyTorch.")
    print("Environment: macOS + Metal (MPS) OK\n")

verify_macos_env()

# ---------------------------------------------------------------------------
# Hyperparameters (agent edits these directly — no CLI flags needed)
# ---------------------------------------------------------------------------

# Model architecture
ASPECT_RATIO  = 64    # model_dim = depth * ASPECT_RATIO
HEAD_DIM      = 64    # smaller than LLM default — market sequences are compact
WINDOW_PATTERN = "L"  # L=full attention, S=sliding half-window

# Model size
DEPTH = 6             # number of transformer layers

# Optimization
TOTAL_BATCH_SIZE    = 4096   # tokens per gradient step
SEQUENCES_PER_BATCH = 4      # sequences per forward pass (4 × 512 = 2048 tokens/step)
MATRIX_LR           = 0.02
# Note: no UNEMBEDDING_LR — lm_head.weight is tied to wte.weight (weight tying),
# so the unembedding matrix is optimized via the wte parameter group.
EMBEDDING_LR        = 0.2
SCALAR_LR         = 0.5
ADAM_BETAS        = (0.8, 0.95)
WEIGHT_DECAY      = 0.0
WARMUP_RATIO      = 0.1    # fraction of budget for LR warmup
WARMDOWN_RATIO    = 0.2    # fraction of budget for LR cooldown
FINAL_LR_FRAC     = 0.1    # final LR as fraction of peak

# Trading-specific
DIRECTION_LOSS_WEIGHT = 1.0   # weight on direction cross-entropy vs auxiliary losses
AUX_PRICE_LOSS        = False  # if True, also predict next price bin (auxiliary)

# ---------------------------------------------------------------------------
# GPT Model (reused from original autoresearch with output head swapped)
# ---------------------------------------------------------------------------

@dataclass
class GPTConfig:
    sequence_len: int = MAX_SEQ_LEN
    vocab_size: int = VOCAB_SIZE
    n_layer: int = 6
    n_head: int = 4
    n_kv_head: int = 4    # MQA: set < n_head for grouped-query attention
    n_embd: int = 256
    window_pattern: str = "L"


class CausalSelfAttention(nn.Module):
    def __init__(self, config: GPTConfig, window_size: int):
        super().__init__()
        assert config.n_embd % config.n_head == 0
        self.n_head    = config.n_head
        self.n_kv_head = config.n_kv_head
        self.head_dim  = config.n_embd // config.n_head
        self.window    = window_size

        # Q projects all heads; K/V project only kv_heads (MQA)
        self.q_proj = nn.Linear(config.n_embd, config.n_head   * self.head_dim, bias=False)
        self.k_proj = nn.Linear(config.n_embd, config.n_kv_head * self.head_dim, bias=False)
        self.v_proj = nn.Linear(config.n_embd, config.n_kv_head * self.head_dim, bias=False)
        self.o_proj = nn.Linear(config.n_embd, config.n_embd, bias=False)

    def forward(self, x, cos, sin):
        b, t, c = x.shape
        q = self.q_proj(x).view(b, t, self.n_head,    self.head_dim).transpose(1, 2)
        k = self.k_proj(x).view(b, t, self.n_kv_head, self.head_dim).transpose(1, 2)
        v = self.v_proj(x).view(b, t, self.n_kv_head, self.head_dim).transpose(1, 2)

        # RoPE
        q = apply_rotary(q, cos, sin)
        k = apply_rotary(k, cos, sin)

        # Expand KV heads to match Q heads
        if self.n_kv_head != self.n_head:
            reps = self.n_head // self.n_kv_head
            k = k.repeat_interleave(reps, dim=1)
            v = v.repeat_interleave(reps, dim=1)

        # Sliding window mask (or full causal if window < 0)
        if self.window > 0 and t > self.window:
            mask = torch.ones(t, t, dtype=torch.bool, device=x.device).tril()
            mask &= torch.ones(t, t, dtype=torch.bool, device=x.device).tril(self.window - 1)
            y = F.scaled_dot_product_attention(q, k, v, attn_mask=mask)
        else:
            y = F.scaled_dot_product_attention(q, k, v, is_causal=True)

        y = y.transpose(1, 2).contiguous().view(b, t, c)
        return self.o_proj(y)


class MLP(nn.Module):
    def __init__(self, config: GPTConfig):
        super().__init__()
        hidden = 4 * config.n_embd
        self.gate = nn.Linear(config.n_embd, hidden, bias=False)
        self.up   = nn.Linear(config.n_embd, hidden, bias=False)
        self.down = nn.Linear(hidden, config.n_embd, bias=False)

    def forward(self, x):
        return self.down(F.silu(self.gate(x)) * self.up(x))


class Block(nn.Module):
    def __init__(self, config: GPTConfig, window_size: int):
        super().__init__()
        self.ln1  = nn.LayerNorm(config.n_embd)
        self.attn = CausalSelfAttention(config, window_size)
        self.ln2  = nn.LayerNorm(config.n_embd)
        self.mlp  = MLP(config)

    def forward(self, x, cos, sin):
        x = x + self.attn(self.ln1(x), cos, sin)
        x = x + self.mlp(self.ln2(x))
        return x


def apply_rotary(x, cos, sin):
    """Apply RoPE to query or key tensor."""
    _b, _h, _t, d = x.shape
    x1, x2 = x[..., :d//2], x[..., d//2:]
    return torch.cat([x1 * cos - x2 * sin, x1 * sin + x2 * cos], dim=-1)


def build_rope(seq_len: int, head_dim: int, device, base: float = 10000.0):
    theta = 1.0 / (base ** (torch.arange(0, head_dim, 2, device=device).float() / head_dim))
    pos   = torch.arange(seq_len, device=device).float()
    freqs = torch.outer(pos, theta)
    cos   = freqs.cos()[None, None, :, :]  # (1, 1, T, D/2)
    sin   = freqs.sin()[None, None, :, :]
    return cos, sin


class GPT(nn.Module):
    def __init__(self, config: GPTConfig):
        super().__init__()
        self.config = config

        # Sliding window schedule from WINDOW_PATTERN
        # "L" → all full-context; "LS" → alternating full / half-context
        self.window_sizes = self._parse_window_pattern(config.window_pattern, config.n_layer)

        self.wte    = nn.Embedding(config.vocab_size, config.n_embd)
        self.blocks = nn.ModuleList([
            Block(config, self.window_sizes[i]) for i in range(config.n_layer)
        ])
        self.ln_f   = nn.LayerNorm(config.n_embd)

        # Output head: project to VOCAB_SIZE for direction classification
        # Only 3 of VOCAB_SIZE outputs really matter (UP/DOWN/FLAT),
        # but full-vocab cross-entropy makes training signal richer.
        self.lm_head = nn.Linear(config.n_embd, config.vocab_size, bias=False)

        # Weight tying (reuse embedding table as output projection)
        self.lm_head.weight = self.wte.weight

        # RoPE buffers
        cos, sin = build_rope(config.sequence_len, config.n_embd // config.n_head,
                              device=torch.device("cpu"))
        self.register_buffer("cos", cos)
        self.register_buffer("sin", sin)

    def _parse_window_pattern(self, pattern: str, n_layer: int) -> list[int]:
        """
        Map window pattern string to per-layer window sizes.
        L = full causal (-1), S = half-context window.
        Pattern repeats to fill n_layer.
        """
        half = MAX_SEQ_LEN // 2
        char_map = {"L": -1, "S": half}
        sizes = [char_map[c] for c in pattern]
        return [sizes[i % len(sizes)] for i in range(n_layer)]

    def init_weights(self):
        for m in self.modules():
            if isinstance(m, nn.Linear) or isinstance(m, nn.Embedding):
                nn.init.normal_(m.weight, std=0.02)
            elif isinstance(m, nn.LayerNorm):
                nn.init.ones_(m.weight)
                nn.init.zeros_(m.bias)

    def forward(self, idx, targets=None, reduction="mean"):
        """
        idx:     (B, T) integer token ids
        targets: (B,) target direction token ids (for training)
                 OR None (inference — returns logits only)

        Returns:
            loss (scalar) if targets given
            logits (B, VOCAB_SIZE) if targets is None
        """
        b, t = idx.shape
        cos  = self.cos[:, :, :t, :]
        sin  = self.sin[:, :, :t, :]

        x = self.wte(idx)  # (B, T, n_embd)
        for block in self.blocks:
            x = block(x, cos, sin)
        x = self.ln_f(x)

        if targets is not None:
            # Use last-position representation for direction prediction
            logits = self.lm_head(x[:, -1, :])  # (B, VOCAB_SIZE)
            loss   = F.cross_entropy(logits, targets, reduction=reduction)
            return loss
        else:
            logits = self.lm_head(x[:, -1, :])  # (B, VOCAB_SIZE)
            return logits

    def num_params(self) -> int:
        return sum(p.numel() for p in self.parameters())

    def setup_optimizer(self, embedding_lr, matrix_lr,
                        weight_decay, adam_betas, scalar_lr):
        """
        MuonAdamW: Muon for transformer weight matrices, AdamW for everything else.
        Reused verbatim from original autoresearch optimizer.

        Note: lm_head.weight is tied to wte.weight, so there is no separate
        unembedding parameter group — the unembedding matrix is trained via wte.
        """
        # Separate parameter groups by shape and type
        matrix_params = []
        vector_params = []
        scalar_params  = []

        # Track params already assigned to the explicit embedding group to avoid duplicates
        embedding_param_ids = {id(self.wte.weight)}

        for name, p in self.named_parameters():
            if not p.requires_grad:
                continue
            if id(p) in embedding_param_ids:
                continue  # already in embedding AdamW group
            if p.ndim >= 2 and "wte" not in name and "lm_head" not in name:
                matrix_params.append(p)
            elif p.ndim == 1:
                scalar_params.append(p)
            else:
                vector_params.append(p)

        param_groups = [
            # Embedding (also covers tied unembedding via weight tying): AdamW
            {"kind": "adamw", "params": [self.wte.weight],
             "lr": embedding_lr, "betas": adam_betas, "weight_decay": weight_decay},
            # Scalars: AdamW with high LR
            {"kind": "adamw", "params": scalar_params,
             "lr": scalar_lr, "betas": adam_betas, "weight_decay": 0.0},
            # Vectors (2D params not caught by matrix/embedding branches): AdamW
            {"kind": "adamw", "params": vector_params,
             "lr": scalar_lr, "betas": adam_betas, "weight_decay": 0.0},
        ]

        # Muon per unique shape (same as original)
        shapes = {p.shape for p in matrix_params}
        for shape in sorted(shapes, key=lambda s: s[0]):
            group_params = [p for p in matrix_params if p.shape == shape]
            param_groups.append({
                "kind": "muon", "params": group_params,
                "lr": matrix_lr, "momentum": 0.95, "ns_steps": 5,
                "beta2": 0.95, "weight_decay": weight_decay,
            })

        optimizer = MuonAdamW(param_groups)
        for group in optimizer.param_groups:
            group["initial_lr"] = group["lr"]
        return optimizer


# ---------------------------------------------------------------------------
# Optimizer: MuonAdamW (single GPU — reused from original)
# ---------------------------------------------------------------------------

class MuonAdamW(torch.optim.Optimizer):
    """
    Combined Muon (for matrices) + AdamW (for embeddings/scalars).
    Source: original autoresearch train.py — DO NOT modify the math here.
    """

    def __init__(self, param_groups):
        defaults = {}
        super().__init__(param_groups, defaults)

    @torch.no_grad()
    def step(self):
        for group in self.param_groups:
            kind = group["kind"]
            lr   = group["lr"]

            if kind == "adamw":
                betas = group.get("betas", (0.9, 0.999))
                wd    = group.get("weight_decay", 0.0)
                for p in group["params"]:
                    if p.grad is None:
                        continue
                    state = self.state[p]
                    if not state:
                        state["step"] = 0
                        state["m"]    = torch.zeros_like(p)
                        state["v"]    = torch.zeros_like(p)
                    state["step"] += 1
                    m, v = state["m"], state["v"]
                    g = p.grad
                    m.mul_(betas[0]).add_(g, alpha=1 - betas[0])
                    v.mul_(betas[1]).addcmul_(g, g, value=1 - betas[1])
                    bc1 = 1 - betas[0] ** state["step"]
                    bc2 = 1 - betas[1] ** state["step"]
                    step_size = lr / bc1
                    denom = (v.sqrt() / math.sqrt(bc2)).add_(1e-8)
                    p.addcdiv_(m, denom, value=-step_size)
                    if wd > 0:
                        p.mul_(1 - lr * wd)

            elif kind == "muon":
                momentum = group.get("momentum", 0.95)
                ns_steps = group.get("ns_steps", 5)
                beta2    = group.get("beta2", 0.95)
                wd       = group.get("weight_decay", 0.0)
                for p in group["params"]:
                    if p.grad is None:
                        continue
                    state = self.state[p]
                    if not state:
                        state["step"] = 0
                        state["buf"]  = torch.zeros_like(p)
                        state["v"]    = torch.zeros_like(p)
                    state["step"] += 1
                    buf, v = state["buf"], state["v"]
                    g = p.grad
                    buf.mul_(momentum).add_(g)
                    v.mul_(beta2).addcmul_(g, g, value=1 - beta2)
                    # Newton-Schulz orthogonalization (ns_steps iterations)
                    u = buf / (v.sqrt().add_(1e-8))
                    u = self._ns_orthogonalize(u, ns_steps)
                    scale = max(p.shape) ** 0.5
                    p.add_(u, alpha=-lr * scale)
                    if wd > 0:
                        p.mul_(1 - lr * wd)

    def _ns_orthogonalize(self, g: torch.Tensor, steps: int) -> torch.Tensor:
        """Newton-Schulz iteration to orthogonalize a matrix."""
        if g.ndim < 2:
            return g
        a, b, c = (3.4445, -4.7750, 2.0315)
        x = g / (g.norm() + 1e-7)
        if g.shape[-2] > g.shape[-1]:
            x = x.T
        for _ in range(steps):
            attn = x @ x.T
            x = a * x + (b * attn + c * attn @ attn) @ x
        if g.shape[-2] > g.shape[-1]:
            x = x.T
        return x


# ---------------------------------------------------------------------------
# Main training loop
# ---------------------------------------------------------------------------

def build_model_config(depth: int) -> GPTConfig:
    base_dim  = depth * ASPECT_RATIO
    model_dim = ((base_dim + HEAD_DIM - 1) // HEAD_DIM) * HEAD_DIM
    num_heads = model_dim // HEAD_DIM
    return GPTConfig(
        sequence_len=MAX_SEQ_LEN,
        vocab_size=VOCAB_SIZE,
        n_layer=depth,
        n_head=num_heads,
        n_kv_head=num_heads,
        n_embd=model_dim,
        window_pattern=WINDOW_PATTERN,
    )


def get_lr_schedule(progress: float) -> float:
    """
    Trapezoidal LR schedule.
    progress ∈ [0, 1] where 1 = end of TIME_BUDGET.
    """
    if progress < WARMUP_RATIO:
        return progress / WARMUP_RATIO
    elif progress > 1.0 - WARMDOWN_RATIO:
        frac = (1.0 - progress) / WARMDOWN_RATIO
        return FINAL_LR_FRAC + (1.0 - FINAL_LR_FRAC) * frac
    return 1.0


def main():
    device = torch.device("mps")
    print(f"Device: {device}")

    config = build_model_config(DEPTH)
    print(f"Model config: {asdict(config)}")

    with torch.device("meta"):
        model = GPT(config)
    model.to_empty(device=device)
    model.init_weights()
    print(f"Parameters: {model.num_params():,}")

    tokens_per_step = SEQUENCES_PER_BATCH * MAX_SEQ_LEN
    assert TOTAL_BATCH_SIZE % tokens_per_step == 0, \
        f"TOTAL_BATCH_SIZE={TOTAL_BATCH_SIZE} not divisible by tokens_per_step={tokens_per_step}"
    grad_accum_steps = TOTAL_BATCH_SIZE // tokens_per_step

    optimizer = model.setup_optimizer(
        embedding_lr=EMBEDDING_LR,
        matrix_lr=MATRIX_LR,
        weight_decay=WEIGHT_DECAY,
        adam_betas=ADAM_BETAS,
        scalar_lr=SCALAR_LR,
    )

    train_loader = make_dataloader(SEQUENCES_PER_BATCH, MAX_SEQ_LEN, "train")

    # Autocast context (MPS doesn't support bfloat16 autocast as of PyTorch 2.6)
    autocast_ctx = contextlib.nullcontext()

    num_steps    = 0
    total_tokens = 0
    t_start      = time.time()
    t_train_start: float | None = None
    training_time = 0.0

    print("\nStarting training loop...")

    while True:
        # --- Measure training time (excludes first-batch compilation overhead) ---
        if t_train_start is None:
            t_train_start = time.time()

        training_time = time.time() - t_train_start
        progress = training_time / TIME_BUDGET
        if training_time >= TIME_BUDGET:
            break

        # --- LR schedule ---
        lr_scale = get_lr_schedule(progress)
        for group in optimizer.param_groups:
            group["lr"] = group["initial_lr"] * lr_scale

        # --- Gradient accumulation ---
        optimizer.zero_grad()
        loss_accum = 0.0

        for _ in range(grad_accum_steps):
            x, y = next(train_loader)
            with autocast_ctx:
                loss = model(x, y)
            loss = loss / grad_accum_steps
            loss.backward()
            loss_accum += loss.item()

        # Gradient clipping
        nn.utils.clip_grad_norm_(model.parameters(), 1.0)
        optimizer.step()

        num_steps    += 1
        total_tokens += TOTAL_BATCH_SIZE

        if num_steps % 50 == 0:
            print(f"  step={num_steps:5d} | loss={loss_accum:.4f} | "
                  f"lr_scale={lr_scale:.3f} | tokens={total_tokens/1e6:.2f}M | "
                  f"time={training_time:.0f}s/{TIME_BUDGET}s")

    # --- Final evaluation ---
    print("\nRunning final evaluation...")
    model.eval()
    metrics = evaluate_trading_metric(model, batch_size=SEQUENCES_PER_BATCH)
    total_seconds = time.time() - t_start

    # Save best checkpoint
    os.makedirs("models", exist_ok=True)
    ckpt_path = f"models/ckpt_sharpe{-metrics['val_neg_sharpe']:.3f}.pt"
    torch.save({
        "model_state": model.state_dict(),
        "config":      asdict(config),
        "metrics":     metrics,
        "hyperparams": {
            "depth": DEPTH, "aspect_ratio": ASPECT_RATIO,
            "head_dim": HEAD_DIM, "window_pattern": WINDOW_PATTERN,
            "total_batch_size": TOTAL_BATCH_SIZE,
        },
    }, ckpt_path)
    print(f"Checkpoint saved: {ckpt_path}")

    # --- Summary (matches original format for agent parsing) ---
    print()
    print("---")
    print(f"val_neg_sharpe:    {metrics['val_neg_sharpe']:.6f}")
    print(f"val_accuracy:      {metrics['val_accuracy']:.6f}")
    print(f"val_kelly_frac:    {metrics['val_kelly_frac']:.6f}")
    print(f"training_seconds:  {training_time:.1f}")
    print(f"total_seconds:     {total_seconds:.1f}")
    print(f"total_tokens_M:    {total_tokens/1e6:.1f}")
    print(f"num_steps:         {num_steps}")
    print(f"num_params_M:      {model.num_params()/1e6:.1f}")
    print(f"depth:             {DEPTH}")


if __name__ == "__main__":
    main()
