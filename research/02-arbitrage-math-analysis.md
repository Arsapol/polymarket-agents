# Polymarket 5-Min Crypto "Arbitrage" -- Quantitative Analysis

**Evaluating the claim: $2,314 profit, 70% win rate, one night**

## TL;DR

A viral claim of making $2,314 in one night via "5-minute BTC/ETH micro-arbitrage" on Polymarket is **almost certainly exaggerated or fabricated**. The math reveals a fundamental contradiction: true arbitrage has a 100% win rate by definition, but the poster claims 70% -- indicating directional speculation mislabeled as arbitrage. At the 3% taker fee, genuine arbitrage requires >2.91-cent mispricings (extremely rare on liquid markets), and micro-profit stacking to $2,314 would require 100K+ trades -- far exceeding API limits.

---

## 1. Expected Value Model

### The Arbitrage Setup

Buy YES at price `p`, buy NO at price `(1 - p - epsilon)`:

```
Total cost   = p + (1 - p - epsilon) = 1 - epsilon
Settlement   = $1.00 (always -- one side wins)
Gross profit = epsilon
```

### Fee Impact (15-Min Crypto Markets)

```
fee_YES    = taker_rate * p
fee_NO     = taker_rate * (1 - p - epsilon)
total_fee  = taker_rate * (1 - epsilon)  ~=  taker_rate  (since epsilon is small)
```

### Net EV Per Trade

```
Net EV = epsilon * (1 + taker_rate) - taker_rate
```

### Break-Even Mispricing

```
epsilon_breakeven = taker_rate / (1 + taker_rate)
```

### Numerical Results

| Taker Fee | Break-Even Mispricing | 1c epsilon | 2c epsilon | 3c epsilon | 5c epsilon |
|---|---|---|---|---|---|
| 1% | 0.99c | +$0.0001 | +$0.0102 | +$0.0203 | +$0.0405 |
| 2% | 1.96c | -$0.0098 | +$0.0004 | +$0.0106 | +$0.0310 |
| 3% | 2.91c | -$0.0197 | -$0.0094 | +$0.0009 | +$0.0215 |

**Critical finding:** At 3% taker fee, mispricing must exceed **2.91 cents** for any profit. On a fully collateralized binary market with active market makers, this is extremely unlikely to persist.

**Maker order exception:** At 0% maker fee, any `epsilon > 0` is profitable. But maker orders sit on the book and may not fill before the mispricing closes. Both legs cannot execute simultaneously as maker.

---

## 2. Profit Plausibility Check

### API & Trade Count Constraints

```
Night duration:  8 hours = 480 minutes
API limit:       100 req/min (free tier)
Requests/trade:  3 (check book + place YES + place NO)
Max trades:      16,000 (free tier), ~80,000 (MM tier)
```

### If True Arbitrage (100% Win Rate, 3% Fee)

| Mispricing | Net Profit/Trade | Trades Needed for $2,314 | Feasible (Free Tier)? |
|---|---|---|---|
| 1c | -$0.0197 (LOSS) | Impossible | -- |
| 2c | -$0.0094 (LOSS) | Impossible | -- |
| 3c | +$0.0009 | 2,571,429 | NO |
| 5c | +$0.0215 | 107,628 | NO |
| 10c | +$0.0730 | 31,699 | NO (need MM tier) |

### If Directional Betting (70% Win Rate)

| Bet Size | EV/Trade | Trades Needed | Feasible? |
|---|---|---|---|
| $100 | +$36.90 | 63 | YES |
| $500 | +$184.50 | 13 | YES |
| $1,000 | +$369.00 | 7 | YES |
| $2,000 | +$738.00 | 4 | YES |

### The 70% Win Rate Paradox

> **True arbitrage has 100% win rate by definition.** You lock in profit by buying both sides below $1.00.
>
> **70% win rate implies directional speculation, NOT arbitrage.** The poster is either misusing the term or fabricating the strategy.

---

## 3. Kelly Criterion Analysis

### Formula

```
f* = (b * w - (1 - w)) / b

where:
  w  = probability of winning
  b  = net odds (profit per $1 wagered on a win)
  f* = optimal fraction of bankroll to wager
```

### Results at 3% Taker Fee

| Win Prob | Price | Net Odds | Kelly f* | Half-Kelly | EV per $ |
|---|---|---|---|---|---|
| 60% | $0.50 | 0.942 | 10.8% | 5.4% | +$0.0230 |
| 65% | $0.50 | 0.942 | 22.0% | 11.0% | +$0.0745 |
| 70% | $0.50 | 0.942 | 33.1% | 16.6% | +$0.1260 |
| 75% | $0.50 | 0.942 | 44.2% | 22.1% | +$0.1775 |

### Bankroll Requirements for $2,314/Night (70% WR, Half-Kelly)

| Bankroll | Bet Size | EV/Trade | Trades Needed |
|---|---|---|---|
| $5,000 | $828 | ~$105 | ~22 |
| $10,000 | $1,655 | ~$210 | ~11 |
| $25,000 | $4,138 | ~$526 | ~4.4 |
| $50,000 | $8,275 | ~$1,051 | ~2.2 |

---

## 4. Break-Even Analysis

### Minimum Edge Formula

```
min_edge = (fee + half_spread + slippage) / (1 - fee)
```

| Scenario | Fee | Half-Spread | Slippage | Min Edge |
|---|---|---|---|---|
| Best case | 1% | 1.0c | 0.5c | 2.53% |
| Typical | 3% | 2.0c | 1.0c | 6.19% |
| Worst case | 3% | 3.0c | 2.0c | 8.25% |

### Minimum Win Rate (Even Money Bets at p=0.50)

```
min_WR = 0.50 + total_cost / 2
```

| Total Cost | Min Win Rate |
|---|---|
| 3% | 51.5% |
| 6% | 53.0% |
| 10% | 55.0% |
| 15% | 57.5% |

**For arbitrage at 3% taker (both sides):** Approximate minimum mispricing needed is ~7 cents. A 7-cent mispricing on a liquid binary market is essentially impossible -- market makers would close it instantly.

---

## 5. Buy / Hold / Sell Signal Framework

### Signal Definitions

```
BUY:   |p_true - p_market| > cost + k * sigma
HOLD:  |p_true - p_market| <= cost + k * sigma
SELL:  Edge eroded    -- |p_true - p_market| < cost / 2
       Target hit     -- unrealized PnL >= target
       Stop loss      -- unrealized PnL <= -stop_loss
       Time decay     -- time_remaining < min_time
```

### True Probability Estimation (Lognormal Model)

For 5-min crypto binary contracts ("Will BTC be above $K at expiry?"):

```
p_true = Phi(ln(S/K) / (sigma * sqrt(tau)))

S     = current BTC price (from external exchange)
K     = strike price in the Polymarket contract
sigma = annualized realized volatility
tau   = time remaining (in years)
Phi   = standard normal CDF
```

**Example:** BTC = $87,100, Strike = $87,000, 3 min remaining, 60% annual vol:

```
tau   = 3 / (365.25 * 24 * 60) = 5.71e-6 years
d     = ln(87100/87000) / (0.60 * sqrt(5.71e-6)) = 0.80
p_true = Phi(0.80) = 78.8%
```

If market price = $0.55, cost = $0.04:
- Edge = 78.8% - 55% = 23.8%
- Threshold (k=1.5) = 4% + 1.5 * 3% = 8.5%
- **BUY signal: YES** (edge exceeds threshold)

### Position Sizing (Fractional Kelly)

```
edge    = p_true - p_market - cost
odds    = (1 - p_market) / p_market
kelly_f = (odds * p_true - (1 - p_true)) / odds
shares  = bankroll * kelly_fraction * max(kelly_f, 0) / p_market
```

---

## 6. Risk Metrics

### Sharpe Ratio

| Win Rate | Sharpe/Trade | Annualized Sharpe (50 trades/day) |
|---|---|---|
| 55% | 0.063 | 8.5 |
| 60% | 0.195 | 26.3 |
| 65% | 0.326 | 44.1 |
| 70% | 0.457 | 61.8 |

> **Sharpe > 3 is world-class. Sharpe > 10 is suspicious.** The claimed 70% WR implies an annualized Sharpe of ~62 -- utterly unrealistic. The best hedge funds achieve Sharpe 2-3.

### Value at Risk (50 trades/day, $100/trade)

| Win Rate | Daily EV | 95% VaR | 99% VaR |
|---|---|---|---|
| 55% | +$195 | ~breakeven | small loss |
| 60% | +$630 | net positive | ~breakeven |
| 70% | +$1,500 | large positive | large positive |

### Ruin Probability (Consecutive Losses at 70% WR)

| Bankroll | Bet Size | Max Consecutive Losses Before Ruin | P(Ruin Streak) |
|---|---|---|---|
| $5,000 | $100 | 48 | 2.55e-25 |
| $10,000 | $500 | 19 | 1.16e-10 |
| $25,000 | $2,000 | 12 | 5.31e-07 |

---

## 7. Verdict

| Aspect | Assessment |
|---|---|
| "Arbitrage" description | **IMPLAUSIBLE.** True arb requires >2.91c mispricings after 3% fees. Rarely exists. |
| "70% win rate" | **CONTRADICTORY.** True arb = 100% WR. 70% WR = directional betting, not arb. |
| "$2,314 in one night" | **POSSIBLE** with large directional bets (~$2K/trade) IF 70% edge is genuine. |
| "Micro-profit stacking" | **IMPLAUSIBLE.** At 1-2c/trade, need 100K+ trades, exceeding API limits by 6-20x. |

### The Mathematical Bottom Line

```
"Arbitrage" + "70% win rate" = CONTRADICTION

True arbitrage    --> 100% win rate (by definition)
70% win rate      --> directional speculation (not arbitrage)
```

### Realistic P&L Scenarios

- **True Micro-Arbitrage (both sides):** Realistic nightly profit: $0-$50 (if mispricings exist at all)
- **Directional Betting (mislabeled as "arbitrage"):** IF genuine 70% edge: $500-$3,000/night plausible with $10K+ bankroll. But 70% edge on 5-min crypto is extremely hard to maintain. Edge decay: 70% -> 55% within days/weeks.
- **Most Likely Explanation:** One lucky night of directional betting, dressed up as "arbitrage" for social media engagement. Survivorship bias + cherry-picked PnL.

---

## Appendix: Key Formulas Reference

```
Net EV (arbitrage)     :  EV = epsilon*(1+f) - f           [f = taker fee rate]
Break-even mispricing  :  epsilon* = f / (1+f)
Kelly fraction         :  f* = (b*w - (1-w)) / b           [b = odds, w = win prob]
Half-Kelly             :  f*/2
Sharpe (per trade)     :  mu / sigma
Sharpe (annualized)    :  Sharpe_trade * sqrt(trades/year)
VaR (95%)              :  -mu + 1.645 * sigma
Ruin (streak)          :  (1-w)^(B/b)                      [B = bankroll, b = bet]
Min edge (directional) :  (fee + spread/2 + slip) / (1 - fee)
BUY signal             :  |p_true - p_market| > cost + k*sigma
SELL signal            :  |p_true - p_market| < cost/2
True prob (lognormal)  :  Phi(ln(S/K) / (sigma * sqrt(tau)))
```

---

## Key Takeaways

1. **The "arbitrage" claim is a contradiction.** True arbitrage = 100% win rate. A 70% win rate means directional speculation, full stop.
2. **3% taker fees kill micro-arbitrage.** You need >2.91 cents of mispricing per trade just to break even -- virtually nonexistent on liquid markets.
3. **The profit is plausible only as directional betting.** With $10K+ capital and a genuine 70% edge, $2,314/night is mathematically possible but the edge is the extraordinary claim.
4. **The implied Sharpe ratio (~62 annualized) is absurd.** The best hedge funds in the world achieve 2-3. This is a massive red flag.
5. **For a real bot, use the signal framework.** Estimate `p_true` from external exchange data using the lognormal model, trade only when edge exceeds `cost + k*sigma`, size with half-Kelly, and enforce hard stop-losses.
6. **Maker orders are the only way to make micro-arbitrage work.** But execution risk (will the order fill?) makes it unreliable for systematic trading.
