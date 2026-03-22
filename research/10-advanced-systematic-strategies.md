# Advanced Systematic Strategies for Prediction Markets

> **TL;DR:** Nine systematic strategies beyond basic arbitrage and market-making, tailored for prediction markets' unique bounded [0,1] contracts and binary resolution. Best bot-suitable strategies: negative risk arbitrage (risk-free, highest Sharpe), mean reversion (high win rate, Sharpe 1.5-2.5), and pairs trading (cointegration-based, Sharpe 1.5-2.5). Combine 3-5 strategies in a portfolio for best risk-adjusted returns.

---

## 1. Portfolio Rebalancing / Volatility Harvesting

### How It Works

Hold 20-50 prediction market contracts across uncorrelated events. Assign target allocations (equal-weight or conviction-weighted). Rebalance when allocations drift beyond a threshold.

**Shannon's Demon** is the core insight: rebalancing between volatile assets and cash generates alpha even with zero expected returns on the assets themselves.

### Prediction Market Specifics

- Contracts are bounded [0, 1] with natural mean-reversion at extremes -- this amplifies rebalancing alpha
- Contracts resolve to 0 or 1, so "losers" can genuinely go to zero (unlike equities)
- Daily moves of 5-15% on active events make volatility harvesting unusually powerful

### Two Modes

| Mode | Pros | Cons |
|------|------|------|
| **Time-based** (daily/weekly) | Simpler, predictable fee costs | Misses intra-day opportunities |
| **Threshold-based** (>X% drift) | More capital-efficient, captures large dislocations | Requires real-time monitoring |

### Volatility Harvesting Math

For two uncorrelated assets with zero drift and volatility sigma:

```
Rebalancing return ~ sigma^2 / 2   (continuous approximation)
```

With prediction market contracts moving ~10% daily:

```
sigma_daily ~ 0.10
Annualized harvesting ~ 0.10^2 / 2 * 252 ~ 126% gross
```

Reality is lower due to fees, bid-ask spread, correlation, and resolution risk. **Realistic estimate: 15-40% annualized alpha** on a well-constructed 30-contract portfolio.

### Profile

- **Expected Edge:** 15-40% annualized
- **Capital:** $5,000-$50,000 (minimum ~$100-250 per position)
- **Bot Suitability:** Excellent -- inherently systematic and math-driven
- **Traditional Analog:** Bridgewater's All Weather, AQR's risk parity

---

## 2. Grid Trading

### How It Works

Place a ladder of buy and sell limit orders at fixed price intervals across the [0, 1] range. Every price oscillation generates a buy-low-sell-high round trip.

### Grid Parameter Selection

- **Grid spacing:** 1-5 cents (too tight = fees eat profits; too wide = miss trades)
- **Grid range:** Center on current price, extend 10-20 cents each direction
- **Order size:** Uniform or pyramided (larger at extremes)
- **Key insight:** As price approaches 0 or 1, NARROW range and REDUCE size to limit directional risk

### Asymmetric Grid (Prediction Market Innovation)

If your Bayesian view says fair value is $0.55, offset the grid: more buy orders below $0.55, more sell orders above. Combines grid trading with directional conviction.

### Expected Return Per Grid Cycle

```
Grid spacing: $0.03, contract oscillates $0.05 daily
~1-2 round trips/day * $0.03 profit * position size
On $1,000 deployed: ~$15-30/day in ranging market = 550-1100% APY (theoretical)
Realistic: 30-100% APY after fees, slippage, and intermittent ranging
```

### Risks

- **Trending markets:** Grid buys all the way up or sells all the way down
- **Resolution risk:** Binary P&L at resolution can dwarf grid profits
- **Liquidity:** 2-5 cent spreads eat into tight grid profits

### Profile

- **Expected Edge:** 30-100% APY (ranging), negative (trending)
- **Capital:** $1,000-$10,000 per grid
- **Bot Suitability:** Excellent -- purely mechanical
- **Traditional Analog:** Binance grid bots, 3Commas; but [0,1] bound is unique

---

## 3. Pairs Trading / Statistical Arbitrage

### How It Works

Identify pairs of contracts whose prices are structurally correlated, then trade the spread when it diverges from historical norms.

### Prediction Market Pair Examples

1. **"Trump wins presidency"** vs **"Republicans win Senate"** -- correlation ~0.7-0.85
2. **"BTC above $100k by June"** vs **"BTC above $100k by December"** -- December >= June always
3. **"Fed cuts in June"** vs **"Fed cuts in September"** -- sequential events
4. **"Team A wins championship"** vs **"Team A wins semifinal"** -- necessary condition

### Methodology

```
1. Compute rolling cointegration (Engle-Granger test) between contract price series
2. Form spread: S(t) = Price_A(t) - beta * Price_B(t)
3. Compute z-score: z = (S - mean(S)) / std(S)
4. Entry: |z| > 2.0 (2 standard deviations from mean)
5. Exit: z returns to 0, or stop-loss at |z| > 3.5
```

### Cointegration vs Correlation

| Property | Correlation | Cointegration |
|----------|-------------|---------------|
| What it measures | Prices move together in direction | Spread is stationary (mean-reverting) |
| What matters for pairs trading | Less useful | This is what you need |
| Test | Pearson's r | Augmented Dickey-Fuller on spread |

### Profile

- **Expected Edge:** 20-50% annualized, Sharpe 1.5-2.5
- **Capital:** $5,000-$25,000 (both legs + margin)
- **Bot Suitability:** Excellent -- inherently quantitative
- **Main Risk:** Structural breaks (candidate drops out) permanently break the pair

---

## 4. Dollar-Cost Averaging / Position Accumulation

### Three Variants

**Standard DCA:** Buy $500/day for 10 days instead of $5,000 at once. Smooths entry, avoids moving the market (critical on thin prediction market liquidity).

**Pyramiding:** Buy more as price confirms your thesis. If you buy at $0.40 and it moves to $0.45, buy more. Manages risk: wrong thesis = smaller losing position.

**Time-Weighted Accumulation:** For events with known resolution dates:

```
weight(t) = (T - t) / T    where T = resolution date
Daily buy = base_amount * weight(t)
```

Accumulate more aggressively when resolution is far away (higher time value).

### Critical Nuance

Unlike stocks, prediction market contracts RESOLVE. DCA into a losing position = DCA into something going to $0. Price drops often reflect new information, not noise.

### Profile

- **Expected Edge:** Not standalone alpha -- reduces entry variance by ~30-50% vs lump sum
- **Capital:** $1,000-$50,000
- **Bot Suitability:** Good (execution is mechanical, but underlying thesis needs human judgment)

---

## 5. Calendar Spread / Time Arbitrage

### Core Concept

Trade the price difference between contracts on the SAME event but with DIFFERENT time horizons.

```
"BTC above $100k by June 2026" at $0.35
"BTC above $100k by December 2026" at $0.55
Spread ($0.20) = time premium
```

### Structural Relationship

```
P(event by Dec) >= P(event by June)    ALWAYS

P(event by Dec) = P(event by June) + P(event in [June, Dec] | not by June) * P(not by June)
```

If `Price_Dec < Price_June`, it is **pure arbitrage**.

### Why Time Premium Is Systematically Mispriced

1. Retail anchoring on near-term contract, underpricing far-term
2. Liquidity premium: near-term is more liquid, far-term trades at a discount
3. Probability weighting bias (Kahneman): overweight near-term, underweight cumulative far-term
4. Far-dated contracts have wider bid-ask spreads (less efficient pricing)

### Profile

- **Expected Edge:** 10-25% annualized
- **Capital:** $3,000-$20,000
- **Bot Suitability:** Very Good -- term structure modeling is quantitative
- **Traditional Analog:** Options calendar spreads, futures contango/backwardation

---

## 6. Negative Risk Arbitrage (Multi-Outcome Markets)

### How It Works

In a K-outcome market (e.g., "Who wins the election?" with candidates A, B, C, D), the sum of all prices should equal $1.00. When `sum < $1.00`, buying ALL outcomes guarantees profit.

### Example

| Candidate | Price |
|-----------|-------|
| A | $0.45 |
| B | $0.30 |
| C | $0.15 |
| D | $0.08 |
| **Total** | **$0.98** |

Buy all four for $0.98, one resolves to $1.00. **Risk-free profit: $0.02 per set (2.04%).**

### Polymarket's Neg Risk Adapter (CTF)

1. **Merging:** Deposit 1 of each outcome token to get $1 USDC back
2. **Splitting:** Deposit $1 USDC to get 1 of each outcome token

### Frequency and Competition

- Opportunities appear multiple times daily, lasting seconds to minutes
- Typical edge: 0.5-3% per cycle (before fees)
- Edge has compressed from ~5% (2023) to ~1% (2026) as more bots enter
- Speed matters: first bot to fill all legs wins

### Profile

- **Expected Edge:** 50-200% APY realistic (after competition)
- **Sharpe:** 5.0+
- **Capital:** $5,000-$50,000
- **Bot Suitability:** Perfect -- 100% mechanical, zero judgment, pure speed
- **Traditional Analog:** ETF creation/redemption arbitrage, index arbitrage

---

## 7. Momentum / Trend Following

### Do Prediction Markets Trend?

**Yes.** Reasons:

1. Information diffusion is gradual (polls release, pundits analyze, retail catches up)
2. Anchoring bias causes under-reaction to new info
3. Cascade effects as price movement attracts more traders
4. Empirical: BTC prediction contracts showed autocorrelation of 0.15-0.25 at 1-hour intervals

### Signals

- **MA Crossover:** Fast MA (12h) crosses above Slow MA (48h) = BUY
- **Rate of Change (ROC):** Buy when ROC > 5% in 24h
- **Breakout:** Price breaks consolidation range

### Bounded [0,1] -- Critical Difference

Trend following has **asymmetric risk/reward that shifts with price level**:

- A contract at $0.80 has only $0.20 upside but $0.80 downside
- **Rule:** Only follow trends in the middle range ($0.20-$0.80)
- Near $0.95: $0.05 upside, $0.95 downside -- avoid

### Position Sizing for Bounded Contracts

```
Size = base_size * min(price, 1 - price) * 2
```

### Profile

- **Expected Edge:** 15-30% annualized, Sharpe 0.8-1.2
- **Return profile:** Positive skew -- many small losses, few large wins (40-45% monthly win rate, but winners 2-3x larger)
- **Traditional Analog:** CTA / managed futures (AQR, Man AHL, Winton)

---

## 8. Mean Reversion / Overreaction Fading

### Why Prediction Markets Overreact

1. Thin liquidity: $10k order can move price 5-10%
2. Emotional retail: breaking news triggers panic
3. Recency bias: overweight latest data point
4. Cascade/herding: traders follow price movement itself

### Empirical Evidence

After a 10%+ move in 1 hour on Polymarket's 2024 election data, prices reverted **40-60% of the move within 6 hours** on average.

### Signals

- **Bollinger Bands:** 24h MA +/- 2*sigma. Buy at lower band, sell at upper.
- **Z-Score:** Buy when z < -2.0, sell when z > 2.0, exit at |z| < 0.5
- **RSI:** Overbought > 70, Oversold < 30 (use shorter period 6-12 for prediction markets)

### Regime Detection

Use the **Hurst exponent (H)** on rolling 72-hour windows:

| H Value | Regime | Best Strategy |
|---------|--------|---------------|
| H < 0.5 | Mean-reverting | Mean reversion, grid trading |
| H = 0.5 | Random walk | Neither works well |
| H > 0.5 | Trending | Momentum, pyramiding |

### LLM-Augmented Approach

Use Claude API to classify whether news is structural (don't fade) or noise (fade the overreaction). This hybrid quant + NLP approach is a significant novel edge.

### Profile

- **Expected Edge:** 25-50% annualized, Sharpe 1.5-2.5
- **Win Rate:** ~60-65%
- **Bot Suitability:** Excellent -- signal computation is trivial, LLM adds news classification
- **Typical R/R:** Risk $0.05, target $0.08-0.12 (1.6-2.4x)

---

## 9. Yield Farming + Prediction Market Hybrid

### Architecture

| Layer | Purpose | Yield | Risk |
|-------|---------|-------|------|
| Base Yield | Park idle USDC (Aave V3, Compound V3, Morpho) | 3-8% APY | Smart contract risk |
| Enhanced Yield | Stablecoin LP (Curve, Uniswap V3 concentrated) | 5-20% APY | Smart contract + depeg |
| Active Trading | Deploy to prediction markets on opportunity | Strategy-dependent | Strategy-dependent |

### Capital Efficiency Formula

```
Total return = Yield_base * (1 - utilization_rate) + Trading_return * utilization_rate
```

**Example with $50,000:**
- 40% utilized in prediction markets ($20,000) earning 50% = $10,000/year
- 60% idle ($30,000) earning 5% APY = $1,500/year
- Total: $11,500 / $50,000 = **23%** (vs 20% without yield on idle)

### Profile

- **Expected Edge:** +3-8% incremental APY on idle capital
- **Capital:** $10,000+ to justify complexity
- **Bot Suitability:** Very Good -- automated treasury management is well-understood

---

## Strategy Comparison Matrix

| Strategy | Expected APY | Sharpe | Bot Suitability | Capital Min | Complexity | Competition |
|----------|-------------|--------|-----------------|-------------|------------|-------------|
| Portfolio Rebalancing | 15-40% | 1.0-1.5 | Excellent | $5K | Medium | Low |
| Grid Trading | 30-100% | 0.8-1.2 | Excellent | $1K | Low | Medium |
| Pairs Trading | 20-50% | 1.5-2.5 | Excellent | $5K | High | Low |
| DCA / Accumulation | Varies | N/A | Good | $1K | Low | None |
| Calendar Spread | 10-25% | 1.0-1.5 | Very Good | $3K | High | Low |
| Negative Risk Arb | 50-200% | 5.0+ | Perfect | $5K | Medium | High |
| Momentum / Trend | 15-30% | 0.8-1.2 | Very Good | $3K | Medium | Low |
| Mean Reversion | 25-50% | 1.5-2.5 | Excellent | $2K | Medium | Low |
| Yield Farming Hybrid | +3-8% | N/A | Very Good | $10K | Medium | None |

---

## Recommended Multi-Strategy Portfolios

### Conservative Bot (30-60% APY, Max DD 5-10%)
1. Negative Risk Arbitrage (core -- risk-free profits)
2. Yield Farming Hybrid (idle capital management)
3. Portfolio Rebalancing (diversified contract portfolio)

### Moderate Bot (50-120% APY, Max DD 15-25%)
1. Negative Risk Arbitrage (core)
2. Mean Reversion (overreaction fading with LLM news analysis)
3. Pairs Trading (correlated contract spreads)
4. Grid Trading (on ranging markets)
5. Yield Farming Hybrid (treasury management)

### Aggressive Bot (100-300% APY, Max DD 30-50%)
All moderate strategies, plus:
- Momentum / Trend Following (across 20+ markets)
- Calendar Spreads (term structure trading)
- DCA / Pyramiding (high-conviction views from Bayesian model)

---

## Regime Map -- Which Strategy When?

| Market State | Best Strategies | Avoid |
|-------------|----------------|-------|
| Ranging (H < 0.5) | Grid Trading, Mean Reversion | Trend Following |
| Trending (H > 0.5) | Momentum, Pyramiding | Grid Trading, Mean Reversion |
| High Volatility | Mean Reversion, Neg Risk Arb | Tight Grid Trading |
| Low Volatility | Yield Farming, Calendar Spreads | Momentum |
| Near Resolution | Exit Grid, Reduce Rebalancing | DCA, New Grid Setup |
| Post-Resolution | Redeploy to Yield, Find New Pairs | Holding resolved contracts |
| Multi-Outcome Chaos | Negative Risk Arb | Single-leg directional |
| Correlated Events | Pairs Trading | Independent analysis |

Compute the Hurst exponent on rolling 72-hour windows. **Regime transitions are the highest-risk moments** -- reduce position sizes during transitions.

---

## Key Takeaways

1. **Negative risk arbitrage is the king strategy** for bots -- risk-free, highest Sharpe, but increasingly competitive and speed-dependent.
2. **Mean reversion and pairs trading** offer the best risk-adjusted returns (Sharpe 1.5-2.5) for strategies that require some market view.
3. **Bounded [0,1] contracts change everything** -- trend following is dangerous near extremes, grid trading faces binary resolution risk, and position sizing must account for asymmetric payoffs.
4. **Volatility harvesting via rebalancing** is uniquely powerful in prediction markets due to high vol and low correlation -- 15-40% alpha from rebalancing alone.
5. **Regime detection (Hurst exponent)** is the meta-skill -- knowing WHEN to deploy which strategy is more important than any individual strategy.
6. **Multi-strategy portfolios crush single strategies** -- diversify across strategy types, not just market types.
7. **Idle capital should always earn yield** -- the marginal 3-8% from DeFi yield on non-deployed capital compounds meaningfully over time.
