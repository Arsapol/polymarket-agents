# polymarket-agents — CLAUDE.md

## What This Project Is

A multi-market algorithmic trading bot for prediction markets (Polymarket, Kalshi) and crypto exchanges. It uses a multi-model architecture where specialist ML models handle different market categories and regimes, routed by a rule-based dispatcher and blended by a confidence-weighted ensemble.

The project also contains `trading-autoresearch/` — an adaptation of Andrej Karpathy's autonomous ML research framework that runs ~100 overnight experiments to discover the best trading signal model per specialist category.

---

## Project Structure

```
polymarket-agents/
├── src/
│   ├── core/               # Types, event bus, exceptions
│   ├── venues/             # VenueAdapter ABC + per-exchange implementations
│   ├── strategies/         # Strategy ABC + MultiModelStrategy
│   ├── routing/            # RegimeDetector, ModelRouter, EnsembleWeighter
│   ├── execution/          # OrderRouter, RateLimiter
│   ├── risk/               # RiskManager, kelly/fixed-fraction sizing
│   ├── data/               # Async SQLite store
│   └── monitoring/         # Discord/Telegram webhook alerts
├── trading-autoresearch/   # Autonomous ML experiment loop
│   ├── prepare_trading.py  # READ-ONLY: data pipeline + evaluation metric
│   ├── train_trading.py    # AGENT-MODIFIABLE: GPT model + training loop
│   ├── program_trading.py  # Agent instructions (optimize val_neg_sharpe)
│   ├── deploy_inference.py # FastAPI inference server for live bot
│   └── specialists/        # Per-category overnight experiment runners
├── research/               # 13 markdown research documents
├── tests/
│   ├── test_risk/          # RiskManager + sizing tests
│   └── test_routing/       # RegimeDetector + EnsembleWeighter tests
├── config/settings.py      # Pydantic settings
├── scripts/                # Connectivity test scripts
└── .env.example            # Required environment variables
```

---

## Setup

```bash
# Install with dev tools
uv sync

# Copy and fill environment variables
cp .env.example .env

# Verify connectivity to Polymarket + Binance
python scripts/test_connectivity.py
```

---

## Environment Variables

| Variable | Required | Description |
|----------|----------|-------------|
| `POLYMARKET_PRIVATE_KEY` | Yes | Ethereum private key (EIP-712 signing) |
| `POLYMARKET_API_KEY` | Yes | Derived CLOB API key |
| `POLYMARKET_API_SECRET` | Yes | Derived CLOB API secret |
| `POLYMARKET_API_PASSPHRASE` | Yes | Derived CLOB passphrase |
| `POLYMARKET_CHAIN_ID` | Yes | `137` for Polygon mainnet |
| `BINANCE_API_KEY` | No | For crypto price feeds (lead-lag signals) |
| `BINANCE_API_SECRET` | No | For crypto price feeds |
| `KALSHI_API_KEY` | No | Kalshi cross-platform arbitrage |
| `KALSHI_API_SECRET` | No | Kalshi cross-platform arbitrage |
| `MONITORING_DISCORD_WEBHOOK_URL` | No | Alert destination |
| `BOT_MAX_POSITION_PER_MARKET` | No | Default `50` USDC |
| `BOT_MAX_TOTAL_EXPOSURE` | No | Default `200` USDC |
| `BOT_MAX_DAILY_LOSS` | No | Default `50` USDC |
| `BOT_MAX_DRAWDOWN_PCT` | No | Default `0.10` (10%) |

---

## Running Tests

```bash
# All tests (40 tests, all should pass)
pytest tests/ -v

# Specific modules
pytest tests/test_risk/
pytest tests/test_routing/

# With coverage
pytest tests/ --cov=src
```

---

## Key Architecture Decisions

### Signal Flow

```
NormalizedTick
  → RegimeDetector      (Hurst exponent + realized vol + spread + volume)
  → ModelRouter         (rule-based: regime + category → specialist)
  → EnsembleWeighter    (confidence-weighted blend, conflict resolution)
  → RiskManager         (position limits, drawdown, kill switch)
  → OrderRouter         (venue adapter → CLOB execution)
```

### Multi-Model Design

- **Router is rule-based, never learned** — zero overfitting risk at dispatch layer
- **Each specialist has its own validation metric:**
  - Crypto: fee-adjusted Sharpe
  - Politics/Weather: Brier score (probability calibration)
  - Sports: log-loss
  - Convergence (near-resolution): convergence accuracy
- **Conflict resolution:** BUY vs SELL signals require 1.5× weight dominance; otherwise abstain
- **Dedup window:** same symbol suppressed within 5 seconds

### Polymarket-Specific Rules

- **Always prefer maker orders** — taker fee up to 3% on crypto markets; maker is 0%
- **Kelly sizing uses market price:** `f* = (model_prob - market_price) / (1 - market_price)`
  — NOT the simplified `2p - 1` formula
- **Fee must be deducted before reporting P&L** — `update_pnl()` expects net-of-fees values
- **YES token lookup:** filter by `outcome == "yes"` field, never assume index 0

### Risk Circuit Breakers (in priority order)

1. Kill switch: `drawdown >= 15%` → halt all trading, manual reset required
2. Daily loss limit: configurable via `BOT_MAX_DAILY_LOSS`
3. Consecutive loss cooldown: fires after N consecutive losses
4. Per-market position limit: `BOT_MAX_POSITION_PER_MARKET`
5. Total exposure cap: `BOT_MAX_TOTAL_EXPOSURE`

---

## trading-autoresearch

Autonomous overnight ML experiment loop. Adapts Karpathy's autoresearch framework to find the best trading signal model per specialist category.

### How It Works

1. `prepare_trading.py` (READ-ONLY) — downloads Polymarket CLOB history, tokenizes into 4-token sequences `[BOS, price, vol, SEP]`, computes `val_neg_sharpe` as the optimization target
2. `train_trading.py` (AGENT-MODIFIES) — GPT-style transformer with 3-class output head (BUY/HOLD/SELL); agent searches architecture and hyperparameters
3. Each experiment: 5-minute fixed training budget → best checkpoint kept by val metric
4. ~100 experiments per overnight run per specialist

### Running a Specialist Overnight Run

```bash
cd trading-autoresearch
python specialists/run_specialist.py --category crypto
python specialists/run_specialist.py --category politics
```

### Critical Data Rules

- **`prepare_trading.py` is READ-ONLY** — the agent must not modify it
- **Direction token is NEVER in model input** — it is the label `y`, not a feature
- **Temporal splits only** — 60% train / 20% val / 20% test, never shuffled
- **Test set is touched exactly once** — after all experiments complete
- `MAX_SEQ_LEN` must be a multiple of `TOKENS_PER_ROW` (4) — asserted in `make_dataloader`
- `FEE_RATE = 0.02` is included in all simulated returns

### Inference Server

```bash
python trading-autoresearch/deploy_inference.py --checkpoint models/best.pt
# Serves on http://localhost:8000
# POST /predict  — returns BUY/HOLD/SELL + confidence
# GET  /health   — liveness check
```

---

## Research Documents

`research/` contains 13 markdown files from the team analysis sessions:

| File | Content |
|------|---------|
| `01-polymarket-fees-and-mechanics.md` | Fee structure, CLOB, API reference |
| `02-arbitrage-math-analysis.md` | EV model, Kelly, break-even formulas |
| `03-risk-analysis-5min-bot.md` | Monte Carlo, ruin probability |
| `04-contrarian-analysis.md` | Why the viral "ClawdBot" post is affiliate marketing |
| `05-market-microstructure.md` | Order book depth, slippage, execution |
| `06-bot-technical-feasibility.md` | API latency, infra costs, MVP plan |
| `07-cross-market-trading-strategies.md` | Funding rate, stat arb, cross-platform |
| `08-quantitative-math-frameworks.md` | Kelly, Bayesian, Avellaneda-Stoikov |
| `09-cross-market-microstructure.md` | 14 opportunities ranked by composite score |
| `10-advanced-systematic-strategies.md` | Grid, pairs, calendar spreads, DCA |
| `11-rebalancing-math-deep-dive.md` | Shannon's Demon, OU process, risk parity |
| `12-unconventional-strategies.md` | Attention arb, resolution edge, synthetics |
| `13-systematic-strategy-risks.md` | Circuit breakers, correlation, kill switches |

---

## Common Pitfalls

- **Do not use taker orders on crypto markets** — 3% fee destroys any edge under $0.03 mispricing
- **Do not shuffle time-series data** — temporal splits only, always
- **Do not skip `RiskManager.check_signal()`** — the kill switch and position limits live here
- **Do not call `update_pnl()` with gross P&L** — always subtract fees first
- **Do not modify `prepare_trading.py`** — it is READ-ONLY in the autoresearch loop
- **Do not use `torch.load()` without `weights_only=True`** — arbitrary code execution risk
- **Do not rely on `_perf` directly** — use `ModelRouter.get_performance()` public method

---

## Extending the Bot

### Adding a New Venue

1. Implement `VenueAdapter` ABC in `src/venues/`
2. Add API keys to `.env.example` and `config/settings.py`
3. Register in `OrderRouter`

### Adding a New Specialist Model

1. Run overnight: `python specialists/run_specialist.py --category <name>`
2. Best checkpoint saved to `trading-autoresearch/models/`
3. Register specialist in `MultiModelStrategy.__init__`
4. Add routing rule to `ModelRouter`

### Adding a New Strategy

1. Subclass `Strategy` from `src/strategies/base.py`
2. Implement `on_tick(tick: NormalizedTick) -> Signal | None`
3. Register with `OrderRouter`
4. Write tests — minimum 80% coverage required
