# Systematic Strategy Risk Analysis

> **TL;DR:** A quantitative risk framework for every systematic prediction market strategy. The silent killer is the 3% taker fee -- 10 round-trip trades/week on a $1,000 portfolio costs $3,120/year (312% annual drag). Use maker orders exclusively. Rebalancing is unprofitable with taker fees for most portfolios. Grid trading on binary contracts has a fundamental problem: resolution to 0 or 1 guarantees a one-directional move that wipes grid profits. Pairs trading correlation "guarantees" do not exist in prediction markets. The master circuit breaker: 15% drawdown = kill switch, no exceptions.

---

## Fee Structure (Polymarket, March 2026)

| Parameter | Value |
|-----------|-------|
| Taker fee | 3% |
| Maker fee | 0% |
| Polygon gas | ~$0.005 per tx |
| Typical bid-ask spread | 2% (mid-liquidity markets) |
| Slippage per $100 (thin markets) | ~1% additional |

---

## 1. Rebalancing Risk Analysis

### Key Risks

- Transaction costs can EXCEED rebalancing premium (especially at 3% taker)
- Over-rebalancing in trending markets locks in losses (sell winners too early)
- Under-rebalancing misses the volatility harvesting benefit
- Each rebalance is a taxable event (short-term capital gains)
- On Polymarket's CLOB, rebalancing patterns are visible to all participants

### Cost vs. Premium Analysis ($1,000 Portfolio)

The rebalancing premium (volatility harvesting) for an equal-weight portfolio:

```
premium = 0.5 * (1 - 1/N) * sigma^2
```

| Scenario | Positions | Vol (ann.) | Premium | Cost/Rebal (Taker) | Cost/Rebal (Maker) |
|----------|-----------|-----------|---------|-------------------|-------------------|
| Low vol, few | 5 | 30% | 3.6% | $1.75 | $0.10 |
| High vol, few | 5 | 60% | 14.4% | $1.75 | $0.10 |
| Low vol, many | 10 | 30% | 4.1% | $1.75 | $0.10 |
| High vol, many | 10 | 60% | 16.2% | $1.75 | $0.10 |

### Net Value by Frequency ($1,000 portfolio, 10 positions, 60% vol)

| Frequency | Taker Net ($/yr) | Maker Net ($/yr) |
|-----------|-----------------|-----------------|
| Daily | Deeply negative | Marginally positive |
| Weekly | Negative to marginal | Positive |
| Monthly | Marginal | Positive |

### Verdict

- **With taker orders (3%): UNPROFITABLE** for most portfolios. Only viable with >10 uncorrelated positions AND high volatility (>50% annualized).
- **With maker orders (0%): Profitable** at weekly+ frequency for diverse portfolios.
- **Optimal frequency:** Weekly for maker orders, monthly for taker orders.
- **NEVER rebalance daily with taker fees.**

### Recommended Limits

| Parameter | Limit |
|-----------|-------|
| Min rebalance threshold | 10% drift from target weight |
| Max rebalance frequency | 1x/week (maker) or 1x/month (taker) |
| Order type | LIMIT ORDERS ONLY |
| Tax reserve | 25-37% of rebalancing gains |

---

## 2. Grid Trading Risk Analysis

### The Fundamental Problem

Grid trading assumes mean reversion. Binary contracts are **terminal** -- they resolve to 0 or 1. A grid from $0.30 to $0.70 will sell every level as the contract moves to $0.95 on election night, capturing $0.05 per level but missing $0.25+ of upside per level.

### Key Risks

- Binary contracts MUST resolve to 0 or 1 -- grid sells all upside
- Grid trading in trending markets is systematically unprofitable
- Capital locked in unfilled grid orders earns zero return
- With 3% taker fees, grid spacing must exceed ~6% to profit per round-trip
- Grid cannot adapt to new information

### Grid P&L Scenarios

**Tight grid (5c spacing, $0.30-$0.70, $50/level):**

| Metric | Value |
|--------|-------|
| Levels | 8 |
| Capital required | $400 |
| Profit/round-trip (taker) | Negative |
| Profit/round-trip (maker) | ~$0.83 |
| Max loss if trends to $1.00 | Significant (opportunity cost) |
| Max loss if trends to $0.00 | ~$400 (total capital) |
| Round-trips to break even vs trending | Very high with taker fees |

**Wide grid (10c spacing, $0.30-$0.70, $50/level):**

| Metric | Value |
|--------|-------|
| Levels | 4 |
| Capital required | $200 |
| Profit/round-trip (taker) | Marginal |
| Profit/round-trip (maker) | ~$1.67 |
| Round-trips to break even | More feasible |

### Verdict

- **AVOID on binary contracts approaching resolution** (within 2 weeks)
- Only viable on long-dated contracts with genuine mean-reverting dynamics
- Use MAKER orders only
- Grid spacing must be >= 10 cents to survive fee drag
- Always set a "grid kill" price: close grid if contract crosses $0.80 or $0.20

### Recommended Limits

| Parameter | Limit |
|-----------|-------|
| Max portfolio allocation | 15% |
| Grid kill (high) | Contract price > $0.80 |
| Grid kill (low) | Contract price < $0.20 |
| Min grid spacing | max(10 cents, 3 * total_fee_rate) |
| Max time before resolution | Exit 14 days before |
| Loss limit per grid | 2% of total portfolio |

---

## 3. Pairs Trading Risk Analysis

### The Core Risk: Permanent Decorrelation

Prediction market "correlations" can permanently decouple. Unlike equity pairs where mean reversion has economic justification, political/event outcomes are one-shot -- correlation is a bet on joint probability, not a statistical relationship.

### Key Risks

- Correlation breakdown is PERMANENT (not temporary like equities)
- Bounded [0,1] prices mean max loss is $1 per side (100% of position)
- Entry/exit slippage is doubled (two legs to manage)
- Contracts may resolve at different times
- No economic force pulling the spread back

### Example Decorrelations

- **"Trump wins" vs "GOP wins Senate":** Ticket-splitting makes these semi-independent
- **"BTC > 100k" vs "BTC > 90k":** If BTC is at $95k, these move in OPPOSITE directions
- **"Fed cuts June" vs "Fed cuts July":** June cut makes July nearly certain, but June NO makes July uncertain -- asymmetric correlation

### Worst-Case Analysis

| Pair | Spread | Max Loss | Max Loss % | P(decorrelation) |
|------|--------|----------|-----------|------------------|
| Trump/GOP Senate (corr 0.75) | +0.05 | ~$267 | ~133% of capital | ~50% |
| BTC >100k/>90k (corr 0.85) | -0.25 | ~$254 | ~127% of capital | ~39% |
| Fed June/July (corr 0.70) | -0.20 | ~$300 | ~150% of capital | ~55% |

### Critical Insight

Even at 85% correlation, the probability of permanent decorrelation is ~39%. The spread between "Trump wins" and "GOP wins Senate" could widen to $1.00 if Trump wins but the Senate flips blue. This is not a tail event -- it is a plausible political outcome.

### Verdict

- **Only viable for STRUCTURALLY linked contracts** (same underlying event, nested strikes)
- Avoid pairs based on "narrative correlation" (politics, related events)
- If used, treat as TWO independent directional bets, not a hedged position

### Recommended Limits

| Parameter | Limit |
|-----------|-------|
| Max portfolio allocation | 10% per pair |
| Stop-loss | Close if spread widens 2x from entry |
| Max holding period | 30 days |
| Correlation floor | Do not enter if historical correlation < 0.80 |
| Max concurrent pairs | 3 |

---

## 4. Negative Risk / Multi-Outcome Risk Analysis

### Key Risks

- Cannot buy all outcomes simultaneously (sequential execution on CLOB)
- Price movement while executing: outcome 3 moves while you buy outcome 1
- Partial fills: only 2 of 4 outcomes filled = naked directional exposure
- On liquid markets, mispricing < fee cost (no opportunity exists)
- Your buying pattern is visible -- others front-run remaining legs

### The Execution Problem

Buying 4 outcomes sequentially takes 4 separate transactions. Each is VISIBLE to other participants. After your first buy, arbitrageurs see the pattern and front-run remaining legs.

### Profitability Analysis

| Market Type | Prices | Sum | Gross | Fees (3%) | Net | Viable? |
|-------------|--------|-----|-------|-----------|-----|---------|
| 2-outcome (wide) | [0.48, 0.49] | 0.97 | +$0.03 | $0.029 | +$0.001 | Barely |
| 2-outcome (tight) | [0.49, 0.50] | 0.99 | +$0.01 | $0.030 | -$0.020 | No |
| 4-outcome (wide) | [0.22, 0.23, 0.24, 0.25] | 0.94 | +$0.06 | $0.028 | +$0.032 | Yes |
| 4-outcome (tight) | [0.24, 0.25, 0.25, 0.24] | 0.98 | +$0.02 | $0.029 | -$0.009 | No |
| 6-outcome | [0.15, 0.16, 0.16, 0.17, 0.17, 0.15] | 0.96 | +$0.04 | $0.029 | +$0.011 | Marginal |

### Minimum Mispricing Required

```
Min mispricing = taker_fee * price_sum / (1 - taker_fee)
```

For a 2-outcome market: need ~$0.03 total mispricing. For a 4-outcome: need ~$0.03. Liquid markets almost NEVER have this much.

### Verdict

- Requires mispricing > ~3 cents to be profitable
- Liquid markets almost never have sufficient mispricing
- Best on: new markets with thin books, markets with many outcomes (>4)

### Recommended Limits

| Parameter | Limit |
|-----------|-------|
| Max capital per arb | 5% of portfolio |
| Min profit vs slippage | Net profit > 2x estimated slippage |
| Max execution time | Cancel unfilled legs after 30 seconds |
| Min fill rate | Need 80%+ legs filled |
| Order type | LIMIT orders placed simultaneously |

---

## 5. Calendar Spread Risk Analysis

### The Sequential Resolution Trap

Unlike equity calendar spreads where both options expire on known dates, prediction market calendars have ASYMMETRIC resolution. The short leg can resolve at any time (early news), leaving you with naked long exposure that cannot be hedged.

### Key Risks

- Short leg resolves FIRST: if against you, stuck with naked long
- Liquidity differences: longer-dated contracts have wider spreads (3-5x worse)
- Events can accelerate (early resolution = no time for long leg to work)
- No true "roll" mechanism: each contract is independent

### Calendar Spread Scenarios ($100 position size)

| Spread | Short Price | Long Price | Entry Credit | Max Loss (Short=YES) | Max Loss (Short=NO) | Liquidity Risk |
|--------|-----------|-----------|-------------|---------------------|--------------------|-|
| BTC >100k (30d/180d) | $0.50 | $0.40 | +$0.10 | $200 | $0 | 1.9x |
| Fed cut (60d/120d) | $0.45 | $0.55 | -$0.10 | $222 | -$22 | 1.7x |
| Election (90d/180d) | $0.52 | $0.48 | +$0.04 | $192 | $8 | 1.7x |

### Verdict

- **HIGH RISK strategy** due to sequential resolution
- Only viable when you have strong view on TIMING, not just direction
- If short leg resolves against you, you have naked exposure with no hedge

### Recommended Limits

| Parameter | Limit |
|-----------|-------|
| Max portfolio allocation | 5% per spread |
| Min long leg daily volume | $10k |
| Hard stop | Close long leg immediately if short resolves against you |
| Max duration mismatch | 3x (e.g., 30-day short, max 90-day long) |
| Max loss per spread | 3% of portfolio |

---

## 6. Execution Risk -- The Risk Nobody Mentions

### The Core Problem

Rebalancing requires selling winners and buying losers. On thin prediction markets, your trades **move prices against you**. Worse: on Polymarket's CLOB, your rebalancing pattern is **visible to everyone**.

Your systematic rebalancing trades ARE the signal for other bots to:
1. Front-run your buys (buy before you, sell to you at higher price)
2. Fade your sells (wait for your sell to drop the price, buy cheaper)
3. Infer your portfolio composition and strategy

### Execution Cost by Order Size (Book depth: $1,000)

| Order Size | Market Impact | Slippage ($) | Front-Run Risk | Total Cost |
|-----------|--------------|-------------|----------------|-----------|
| $50 | 2.5% | $1.25 | ~14% | ~5.7% |
| $100 | 5.0% | $5.00 | ~26% | ~8.3% |
| $250 | 12.5% | $31.25 | ~53% | ~15.8% |
| $500 | 25.0% | $125.00 | ~78% | ~28.3% |
| $1,000 | 50.0% | $500.00 | ~97% | ~53.3% |

### Information Leakage Analysis

| Pattern | Leakage Level |
|---------|--------------|
| Daily rebalance, large orders | HIGH -- you are the signal for other bots |
| Weekly rebalance, small orders | MEDIUM -- detectable by sophisticated bots |
| Event-driven trade, one-off | LOW -- orders blend into noise |
| Grid order (standing limit) | LOW -- orders blend into noise |

### Mitigation Strategies

1. Use LIMIT orders (maker, 0% fee) instead of market orders
2. RANDOMIZE rebalancing timing (+/- 1-3 days from schedule)
3. SPLIT large orders into multiple smaller orders over hours
4. Add random noise to order sizes (not exactly round numbers)
5. Use ICEBERG orders if supported
6. Rebalance on THRESHOLD, not TIME (less predictable)
7. Accept wider tracking error vs. target weights

### Recommended Limits

| Parameter | Limit |
|-----------|-------|
| Max single order | 20% of best-level book depth |
| Min time between orders (same market) | 60 seconds |
| Randomize execution window | +/- 4 hours from ideal time |
| Max daily rebalancing volume | 5% of portfolio |
| Split orders above | $200 |

---

## 7. Portfolio-Level Systematic Strategy Risks

### The "Everything Breaks" Problem

When Polymarket has a platform-wide event (regulatory news, liquidity crisis, smart contract concern), ALL strategies correlate to ~1.0:

- Rebalancing: cannot rebalance because liquidity dries up
- Grid trading: all orders filled on one side as prices gap
- Pairs trading: all pairs decouple simultaneously
- Negative risk arb: cannot execute any leg

### Stress Correlation

During stress, assume all strategy correlations go to 0.8.

```
Diversification factor = sqrt(rho + (1-rho)/N)
```

For N=6 strategies at rho_stress=0.8: factor = 0.85 (only 15% diversification benefit).

### Example Portfolio Under Stress

| Strategy | Allocation | Sharpe | Max DD | $ at Risk ($10k port) |
|----------|-----------|--------|--------|----------------------|
| Rebalancing | 20% | 0.8 | 15% | $300 |
| Grid Trading | 15% | 0.5 | 25% | $375 |
| Pairs Trading | 10% | 0.6 | 30% | $300 |
| Negative Risk | 20% | 1.2 | 10% | $200 |
| Crypto Lead-Lag | 25% | 1.5 | 20% | $500 |
| Info Edge | 10% | 0.9 | 25% | $250 |

- Portfolio max drawdown (stress): ~17%
- Portfolio max drawdown ($): ~$1,700
- Min strategies for 50% diversification: ~5 truly independent
- P(all strategies lose >5% same day): ~3%

### Diversification Reality

- Need 5+ TRULY INDEPENDENT strategies for meaningful diversification
- "Independent" = different venues, different signals, different timeframes
- Running 5 variants of the same signal on different markets is NOT diversified
- Platform risk (Polymarket down) correlates ALL Polymarket strategies at 1.0

### Overfitting Checklist

- [ ] Out-of-sample data tested? (minimum 30% holdout)
- [ ] Strategy has < 5 free parameters?
- [ ] Works across multiple markets?
- [ ] Edge is explainable (not just "the backtest says so")?
- [ ] Survivorship bias in market selection accounted for?

---

## 8. Master Circuit Breaker Table

These are HARD LIMITS. No strategy overrides them. The RiskManager checks every signal against these before routing to execution.

**Hierarchy: Global > Strategy > Individual Trade**

### Global Circuit Breakers

| Parameter | Limit |
|-----------|-------|
| Max daily loss | 5% of portfolio |
| Max daily loss (hard $) | $500 |
| Max drawdown from peak | 10% |
| Max consecutive losses | 5 trades |
| Cooldown after breach | 60 minutes |
| **Kill switch** | **15% drawdown -- stop everything, manual review required** |

### Strategy-Specific Limits

| Strategy | Max Allocation | Key Limit |
|----------|---------------|-----------|
| Rebalancing | No specific cap | Max cost 0.5% per rebalance, maker only, min 10% drift |
| Grid Trading | 15% | Kill at $0.80/$0.20, exit 14 days before resolution |
| Pairs Trading | 10% per pair | Stop-loss at 2x spread widening, max 3 concurrent |
| Negative Risk | 5% per arb | Cancel unfilled legs after 30s, min 80% fill rate |
| Calendar Spreads | 5% per spread | Close immediately on adverse resolution, max 3x duration mismatch |

### Execution Limits

| Parameter | Limit |
|-----------|-------|
| Max single order vs depth | 20% of best-level depth |
| Min time between orders | 60 seconds |
| Randomize execution | +/- 4 hours |
| Max daily rebalance volume | 5% of portfolio |
| Split threshold | Orders > $200 |

### Implementation Notes

1. Check BEFORE order submission, not after
2. Kill switch (15%) requires MANUAL intervention to reset
3. Cooldown periods are non-negotiable -- no override, no bypass
4. All limits loaded from config (not hardcoded) for tuning
5. Every breach triggers an alert (Discord/Telegram + log)
6. Track time-in-breach: if >3 breaches/day, escalate to kill switch

---

## 9. Position Sizing Recommendations

| Strategy | Method | Fraction | Max Per Trade | Max Concurrent |
|----------|--------|----------|--------------|----------------|
| Rebalancing | Fixed-fraction | 3% of portfolio | $30 on $1k | N/A (portfolio) |
| Grid Trading | Fixed-fraction | 1% per level | $10 per level | 2 grids |
| Pairs Trading | Half-Kelly | 5% per pair | $50 per pair | 3 pairs |
| Negative Risk | Fixed-fraction | 5% of portfolio | $50 per arb | 1 at a time |
| Calendar Spread | Fixed-fraction | 5% of portfolio | $50 per spread | 2 spreads |
| Crypto Lead-Lag | Quarter-Kelly | 2% per trade | $20 per trade | 5 open |
| Info Edge | Half-Kelly | 3% per trade | $30 per trade | 5 open |

### Why Quarter-Kelly, Not Full Kelly

| Kelly Fraction | P(50% drawdown) |
|---------------|----------------|
| Full Kelly | ~50% |
| Half Kelly | ~25% |
| Quarter Kelly | ~6% |

On prediction markets, your edge estimate is UNCERTAIN. Full Kelly with wrong probability estimates = ruin.

### Kelly Adjustment Formula

```
Adjusted Kelly = base_kelly * confidence_factor * (1 - platform_risk)

Where:
  confidence_factor = 0.3 to 0.8 (how certain of your edge)
  platform_risk     = 0.05 (for Polymarket)

Example: Kelly says 20%.
  Adjusted = 0.20 * 0.5 * 0.95 = 9.5% -> round to 5% (quarter Kelly)
```

---

## 10. What Will Actually Kill You (Ranked by Probability x Severity)

| Rank | Risk | Probability | Severity | Details |
|------|------|------------|----------|---------|
| 1 | **Transaction costs** | 100% | Medium | 3% taker fee = $3,120/year on 10 trades/week with $1k portfolio (312% annual cost). FIX: maker orders. |
| 2 | **Overfitting** | 70% | High | Most backtested strategies fail live. Expect 50% of backtest performance. FIX: <5 parameters, explainable edge. |
| 3 | **Platform risk** | 10% | Critical | Polymarket could get regulated, have a bug, lose liquidity. FIX: cap exposure at 50% of total capital. |
| 4 | **Execution / front-running** | 50% | Medium | Rebalancing pattern visible on CLOB. 0.5-2% cost per rebalance. FIX: randomize timing, limit orders. |
| 5 | **Correlation spike** | 20% | High | All "diversified" strategies fail simultaneously. FIX: global circuit breakers, 15% kill switch. |
| 6 | **Position sizing error** | 30% | High | Full Kelly with wrong estimates = ruin. FIX: quarter Kelly, hard dollar limits. |
| 7 | **Liquidity illusion** | 40% | Medium | $500 order on $5k daily volume market moves price 5-10%. FIX: max order = 20% of depth. |

---

## The Golden Rules

```
+---------------------------------------------------------------------+
| 1. Use MAKER orders (0% fee) for all systematic strategies          |
| 2. Never risk >5% of portfolio on a single trade                    |
| 3. Kill switch at 15% drawdown -- no exceptions                     |
| 4. Randomize execution timing to prevent front-running              |
| 5. Expect 50% of backtest performance in live trading               |
| 6. Keep 50% of capital outside any single platform                  |
| 7. If unsure about edge, reduce position size, don't skip the trade |
+---------------------------------------------------------------------+
```

---

## Key Takeaways

1. **The 3% taker fee is the number one risk.** It turns most strategies unprofitable. Use maker orders (0% fee) for everything systematic. This single change is the difference between profit and ruin.
2. **Grid trading has a fundamental design flaw on binary contracts.** Resolution to 0 or 1 is guaranteed, and grids cannot handle one-directional terminal moves. Only use on long-dated contracts with genuine mean-reversion, and kill the grid 14 days before resolution.
3. **Pairs trading "hedges" are illusory in prediction markets.** There is no economic force pulling the spread back. Even at 85% historical correlation, permanent decorrelation has ~39% probability. Treat every pairs trade as two independent directional bets.
4. **Execution risk is the silent portfolio killer.** Your rebalancing pattern on a transparent CLOB is a signal to other bots. Randomize timing, split orders, and use limit orders to mitigate.
5. **The kill switch at 15% drawdown is non-negotiable.** When "everything breaks," strategies that appeared uncorrelated all fail together. The circuit breaker is your last line of defense.
6. **Quarter-Kelly is the right position sizing** for prediction markets where edge estimates are inherently uncertain. Full Kelly has a 50% chance of 50% drawdown; quarter-Kelly reduces that to 6%.
7. **Expect 50% of backtest performance live.** Backtests cannot capture execution costs, front-running, liquidity gaps, or information leakage. Build in a large safety margin.
