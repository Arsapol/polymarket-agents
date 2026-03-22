"""
Mathematical Framework: Autonomous Trading Signal Model
Adapting autoresearch (Karpathy) for Polymarket + Crypto

=============================================================================
1. TOKENIZATION OF MARKET DATA
=============================================================================

Problem: GPT operates on discrete integer tokens from vocab Z_V.
OHLCV data is continuous. We must map R → Z_V.

Vocab size reasoning:
  Text BPE: V=8192 (compresses ~170k English words)
  Market data: far less entropy per observation

  price_return:     256 bins (log-return, covers ±5σ at 0.04σ resolution)
  log_volume:       128 bins (log-scale)
  spread:           64  bins
  days_to_res:      128 bins (clipped to [0,127])
  market_category:  32  bins

  Total: 608 → round to V = 1024 (power-of-2, clean alignment)

Tokenization scheme (quantile bins, recommended):
  For each feature f on calibration dataset D:
    q_k = empirical quantile of f at level k/V_f,  k = 0, ..., V_f
    token(x) = argmin_k |x - q_k|   (nearest quantile bin)

  Advantage over fixed bins: uniform token distribution → no wasted vocab.

Each timestep t → 5 tokens: [price_t, vol_t, spread_t, days_t, cat_t]
Context of 2048 tokens = 409 timesteps of market history.
"""

# Feature vocab allocation
FEATURE_VOCAB = {
    "price_return": {"offset": 0,   "size": 256},   # log-return ln(P_t/P_{t-1})
    "log_volume":   {"offset": 256, "size": 128},   # ln(vol_t / median_vol)
    "spread":       {"offset": 384, "size": 64},    # (ask-bid) / mid_price
    "days_to_res":  {"offset": 448, "size": 128},   # days until resolution
    "category":     {"offset": 576, "size": 32},    # market category int
}
TOTAL_VOCAB_SIZE = 1024
TOKENS_PER_TIMESTEP = 5
CONTEXT_LENGTH = 2048
TIMESTEPS_IN_CONTEXT = CONTEXT_LENGTH // TOKENS_PER_TIMESTEP  # 409


"""
=============================================================================
2. OBJECTIVE METRIC — MATHEMATICAL DERIVATION
=============================================================================

WHY val_bpb FAILS:
  val_bpb = (1/N) Σ -log₂(p(token_i)) / bytes_per_token
  Measures next-token prediction. Does NOT measure trading profitability.
  A model with great bpb can predict wrong directionality with symmetric losses.

CANDIDATE METRICS:

A) Sharpe Ratio:
   S = E[r_t] / σ[r_t] × √(annualization_factor)
   FLAW: penalizes upside volatility equally with downside.
         max_drawdown can be catastrophic even with high Sharpe.

B) Calmar Ratio:
   C = R_annual / MDD
   MDD = max_{t>s} (V_s - V_t) / V_s   (peak-to-trough fraction)
   ADVANTAGE: directly penalizes worst-case loss scenario.
   FLAW: MDD is path-dependent, high-variance estimator — noisy for short backtests.

C) Sortino Ratio:
   Sort = E[r_t] / σ_d[r_t]
   σ_d = sqrt(E[min(r_t - τ, 0)²])   (downside deviation below target τ)
   ADVANTAGE: only penalizes returns below target. Aligns with loss aversion.

D) Kelly Growth Rate (RECOMMENDED for optimization):
   g(f) = E[log(1 + f · r_t)]
   f* = argmax_f g(f) = E[r] / E[r²]   (continuous Kelly fraction)

   PROOF OF OPTIMALITY:
   Let W_T = W_0 · ∏_{t=1}^{T} (1 + f·r_t). Then by LLN:
     lim_{T→∞} (1/T) log(W_T/W_0) = E[log(1 + f·r_t)]  a.s.
   Maximizing expected log-wealth is equivalent to maximizing long-run geometric growth.

   For Polymarket binary outcomes (p = true prob, q = market implied prob):
     f* = p - (1-p)/((1-q)/q) = (p - q) / (1 - q)   [Kelly on binary]
     g* = p·log(p/q) + (1-p)·log((1-p)/(1-q))
        = -KL(true_dist || market_dist)

   INSIGHT: optimal Kelly growth = negative KL divergence from true to market.
   Training objective: minimize KL(model || market) → directly maximizes Kelly growth.

RECOMMENDED METRIC HIERARCHY:
  Primary:   val_kelly = E[log(1 + f*·r_t)]   (optimize wealth directly)
  Secondary: val_sortino                        (penalizes downside only)
  Monitor:   val_calmar                         (detects hidden drawdown)
  Reject if: val_sharpe < 0.5                  (no tradeable edge)
"""

# Metric thresholds
SHARPE_MIN_THRESHOLD = 0.5
SORTINO_MIN_THRESHOLD = 0.8
KELLY_HALF_FRACTION = 0.5          # use half-Kelly for safety
ANNUALIZATION_FACTOR_DAILY = 252
ANNUALIZATION_FACTOR_WEEKLY = 52


"""
=============================================================================
3. ARCHITECTURE ADAPTATIONS FOR MARKET DATA
=============================================================================

A) WHY CAUSAL SELF-ATTENTION WORKS:
   Causal mask: A_ij = 0 if j > i   (no future information leaks)
   This is EXACTLY the no-look-ahead requirement for trading.
   "Given all history up to t, predict distribution over next return."

B) RoPE FOR MARKET TIME-SERIES:
   RoPE encodes relative position via rotation:
     q_m · k_n ∝ Re[q_m · k̄_n · e^{i(m-n)θ}]
   Relative time distance IS meaningful (momentum decays with lag).
   BUT: market time is irregular (weekends, holidays, trading halts).

   RECOMMENDED HYBRID:
     h_t = token_embed(token_t) + calendar_embed(t)
     calendar_embed(t) = MLP(day_of_week, hour_of_day, days_to_event)
   RoPE handles within-session ordering; calendar embeds handle macro periodicity.

C) MULTI-TASK OUTPUT HEAD:
   h_T = TransformerBody(context)[-1]   # last position, shape [d_model]

   Head 1 — Direction (classification):
     p(up) = sigmoid(W_dir @ h_T)

   Head 2 — Magnitude (Gaussian regression):
     μ, log_σ = W_mag @ h_T
     p(r | x) = N(r | μ, exp(log_σ)²)

   Head 3 — Calibration (auxiliary):
     p_cal = softmax(W_cal @ h_T)   # over quantile bins

   Combined loss:
     L = λ_1 · BCE(p_up, y_up)                    [direction]
       + λ_2 · (-log N(r | μ, σ²))                 [magnitude NLL]
       + λ_3 · E[(p_cal - y_actual)²]              [Brier calibration]

   Recommended λ: λ_1=1.0, λ_2=0.5, λ_3=0.1

D) WHY CALIBRATION MATTERS:
   Kelly fraction f* = (p - q) / (1 - q) requires CALIBRATED p.
   If model outputs p=0.9 but true rate is 0.70:
     Intended f* = (0.9-0.5)/(0.5) = 0.80  → massive overbetting → ruin
     Correct  f* = (0.7-0.5)/(0.5) = 0.40  → reasonable position
   Brier score B = (1/N)Σ(p̂_i - y_i)² → add to loss to force calibration.
"""

# Architecture hyperparameters
ARCH_CONFIG = {
    "n_layers": 12,
    "n_heads": 6,
    "d_model": 768,
    "context_length": CONTEXT_LENGTH,
    "vocab_size": TOTAL_VOCAB_SIZE,
    "loss_weights": {"direction": 1.0, "magnitude": 0.5, "calibration": 0.1},
}


"""
=============================================================================
4. TRAIN/VALIDATION/TEST SPLITS FOR TIME-SERIES
=============================================================================

CRITICAL RULE: NEVER shuffle time-series. Always split chronologically.

  Timeline:  |----Train (60%)----|----Val (20%)----|----Test (20%)----|
             t=0                 t=T1              t=T2              t=T3

WALK-FORWARD VALIDATION (more robust):
  Split k: Train [0, T1+(k-1)Δ], Val [T1+(k-1)Δ, T1+kΔ]
  val_kelly = mean(val_kelly_k) across K splits

THE VALIDATION OVERFITTING PROBLEM:
  With N=100 overnight experiments on same val set:
  E[max(S_1,...,S_N)] ≈ μ + σ·Φ⁻¹(1 - 1/N)

  For N=100, Φ⁻¹(0.99) ≈ 2.33:
  Even if all experiments are pure noise (μ=0, σ=1), best val_sharpe ≈ 2.33.
  This LOOKS like a great result but is 100% selection bias.

SOLUTION — THREE-WAY SPLIT:
  Test set: NEVER touched until final model selection.
  Val set:  Used for hyperparameter search and experiment comparison.
  Train:    Gradient updates only.

  Rule: test set evaluation permitted ONCE, on the single best val-set model.
"""

SPLIT_RATIOS = {"train": 0.60, "val": 0.20, "test": 0.20}
WALK_FORWARD_WINDOW_DAYS = 30   # Δ: expand train by this each fold
WALK_FORWARD_N_FOLDS = 5


"""
=============================================================================
5. STATISTICAL SIGNIFICANCE
=============================================================================

T-TEST ON DAILY RETURNS:
  H_0: E[r] = 0   (no edge)
  t = r̄ / (s / √N)
  Reject at α if t > t_{α/2, N-1}

  For N=252 trading days: t_{0.025, 251} ≈ 1.97

MINIMUM N FOR 80% POWER to detect Sharpe=0.5:
  N ≥ (z_{α/2} + z_{β})² / SR²
    ≥ (1.96 + 0.84)² / (0.5)²
    = 7.84 / 0.25
    ≈ 31.4   →  need ≥ 32 independent return observations

  With autocorrelation ρ:   N_eff = N · (1-ρ)/(1+ρ)   [Newey-West adjustment]

MULTIPLE COMPARISONS (K=100 experiments):
  Under null at α=0.05:  E[false positives] = 0.05 × 100 = 5
  Five experiments look significant BY CHANCE.

  Bonferroni correction:
    α_adj = α / K = 0.05 / 100 = 0.0005
    Require t > 3.48 instead of t > 1.96   [very conservative]

  Benjamini-Hochberg (FDR control, preferred):
    Sort p-values: p_(1) ≤ p_(2) ≤ ... ≤ p_(K)
    Reject H_(k) if p_(k) ≤ (k/K) · α
    Controls False Discovery Rate at α. Less conservative than Bonferroni.
    Recommended FDR target: α = 0.05
"""

STAT_CONFIG = {
    "alpha": 0.05,
    "fdr_alpha": 0.05,
    "min_trades_for_significance": 32,
    "bonferroni_n_experiments": 100,       # K
    "bonferroni_alpha_adj": 0.05 / 100,   # = 0.0005
    "min_sharpe_to_report": 0.5,
}


"""
=============================================================================
6. BAYESIAN MODEL AVERAGING
=============================================================================

Framework:
  p(y | x, D) = Σ_{k=1}^{K} p(y | x, θ_k) · w_k

WEIGHT COMPUTATION OPTIONS:

A) BIC Weights (practical, fast):
   BIC_k = k·ln(N) - 2·ln(L_k)
   Δ_k   = BIC_k - min(BIC)
   w_k   = exp(-Δ_k/2) / Σ exp(-Δ_j/2)   (Schwarz weights)

B) Stacking Weights (better predictive performance):
   w* = argmax_w Σ_i log(Σ_k w_k · p_k(y_i | x_i))
   subject to: w_k ≥ 0,  Σ w_k = 1
   → Solved via scipy.optimize.minimize with constraints.

ENSEMBLE PREDICTION:
  p_ens = Σ_k w_k · p_k(r > 0 | x_t)
  μ_ens = Σ_k w_k · μ_k
  σ²_ens = Σ_k w_k · (σ²_k + μ²_k) - μ²_ens   [law of total variance]

KELLY FRACTION FOR ENSEMBLE:
  edge = p_ens - q          (q = market implied probability)
  odds = (1 - q) / q
  f*   = edge / odds        (full Kelly)
  f    = KELLY_HALF_FRACTION · f*   (half-Kelly: conservative, recommended)

UNCERTAINTY-ADJUSTED KELLY (accounts for model disagreement):
  σ_p² = Σ_k w_k · (p_k - p_ens)²   (variance across ensemble members)
  f_adj = f* · (1 - c · σ_p / p_ens)  where c ≈ 1–3 (shrinkage)
  → Higher disagreement among models = smaller position size automatically.
"""

ENSEMBLE_CONFIG = {
    "top_k_models": 10,        # number of checkpoints to ensemble
    "weight_method": "stacking",   # "bic" or "stacking"
    "uncertainty_shrinkage_c": 2.0,
    "min_kelly_fraction": 0.01,    # floor: never bet < 1% of bankroll
    "max_kelly_fraction": 0.25,    # cap: never bet > 25% (even full-Kelly says so)
}


"""
=============================================================================
SUMMARY TABLE
=============================================================================

Component          Chosen Approach                     Rationale
─────────────────────────────────────────────────────────────────────────────
Tokenization       Quantile bins, V=1024               Uniform dist, compact vocab
Primary metric     val_kelly = E[log(1+f*·r)]          Optimizes geometric wealth
Secondary metric   val_sortino                          Penalizes downside only
Architecture       Causal attn + RoPE + calendar emb   Temporal causality + irregular time
Output head        Multi-task: dir + mag + calibration  Calibrated probs required for Kelly
Val split          Walk-forward + held-out test set     Prevents look-ahead + selection bias
Significance       BH-corrected FDR=5%, min N≥32       Controls false discovery in 100 exps
Ensemble           Stacking weights + uncertainty Kelly Optimal combination, risk-aware sizing
=============================================================================
"""
