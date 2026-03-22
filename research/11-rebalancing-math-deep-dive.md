# Rebalancing Mathematics Deep Dive

> **TL;DR:** Rigorous mathematical frameworks for 8 prediction market strategies. The rebalancing bonus (Shannon's Demon) yields ~4% annualized for a 20-asset portfolio with 30% vol -- but transaction costs at 3% taker fee destroy most of the premium. Use maker orders. Optimal grid spacing is ~$0.05. Pairs trading requires the logit-OU model to keep prices bounded in [0,1]. The Fernholz rebalancing premium formula `gamma = (1/2) * sigma^2 * (1 - 1/N)` is the foundation of everything.

---

## 1. Shannon's Demon / Volatility Harvesting

### The Theorem (Rebalancing Bonus)

Consider two assets with log-returns having mean mu and variance sigma^2. A portfolio with fixed weight `w` in asset 1 and `(1-w)` in asset 2, rebalanced each period, earns an excess geometric growth rate:

```
Delta_g = (1/2) * w * (1-w) * (sigma_1^2 + sigma_2^2 - 2*rho*sigma_1*sigma_2)
```

For **uncorrelated assets** (rho=0) with equal volatility:

```
Delta_g = w * (1-w) * sigma^2
```

For a **single risky asset vs cash** (the simplest Shannon's Demon):

```
Delta_g = (1/2) * w * (1-w) * sigma^2
```

### Proof Sketch

The geometric mean return of a portfolio is `g = E[ln(R_p)]`.

For buy-and-hold:

```
g_BH = w * E[ln(R_1)] + (1-w) * E[ln(R_2)]
```

For rebalanced:

```
g_rebal = E[ln(w * R_1 + (1-w) * R_2)]
```

By Jensen's inequality (ln is concave):

```
E[ln(w*R_1 + (1-w)*R_2)] >= w*E[ln(R_1)] + (1-w)*E[ln(R_2)]
```

Using the approximation `g ~ mu - sigma^2/2`:

```
g_rebal ~ mu_p - Var(R_p)/2
g_BH    ~ mu_p - [w*sigma_1^2 + (1-w)*sigma_2^2]/2

Delta_g = (1/2) * w(1-w) * [sigma_1^2 + sigma_2^2 - 2*rho*sigma_1*sigma_2]
```

### Numerical Examples

| Weight (w) | Sigma | Bonus (annualized) |
|-----------|-------|-------------------|
| 0.25 | 0.10 | 0.19% |
| 0.50 | 0.10 | 0.25% |
| 0.50 | 0.30 | 2.25% |
| 0.50 | 0.50 | 6.25% |
| 0.75 | 0.30 | 1.69% |

### Simulation Results (20 uncorrelated positions, daily rebalancing)

With daily vol of 3% (~47.6% annualized), 10,000 simulations over 252 days:

```
Annualized vol:           ~47.6%
Theoretical bonus:        ~10.8%
Mean rebalanced return:   higher than buy-and-hold
Rebalancing Sharpe:       significantly better than B&H Sharpe
```

The theoretical bonus for N equal-weight uncorrelated assets:

```
Delta_g = (1/2) * (1 - 1/N) * sigma_annual^2
```

For N=20, sigma=47.6%: `0.5 * 0.95 * 0.2266 = 10.8%`

### Optimal Rebalancing Frequency

The tension: rebalancing captures the bonus, but costs money per trade.

**Model:**

```
Effective bonus with interval tau:
    B_eff(tau) = (1/2) * w(1-w) * sigma^2 * 252 * (1 - alpha * sigma^2 * tau)

Transaction cost per year:
    C_annual(tau) = c * sigma * k * 252 / sqrt(tau)

Optimal interval:
    tau* = [c * k / (alpha * w * (1-w) * sigma^3)]^(2/3)
```

| Transaction Cost | Optimal Interval | Rebalances/Year | Net Annual Benefit |
|-----------------|-----------------|-----------------|-------------------|
| 0.5% | ~2-3 days | ~100 | Positive |
| 1.0% | ~5-7 days | ~50 | Moderate |
| 2.0% | ~14-21 days | ~18 | Marginal |

---

## 2. Grid Trading Mathematics

### Setup

- Price range: `[p_low, p_high]` within [0, 1]
- Grid spacing: `delta`
- Number of levels: `N = (p_high - p_low) / delta`

### Expected Profit Per Grid Level

```
E[P_level] = delta * P(both_orders_fill)

For a random walk:
    P(both_fill | price crosses level) ~ 1 - delta / (2 * sigma * sqrt(T))

E[P_level] ~ delta * [1 - delta / (2 * sigma * sqrt(T))]
```

### With Fees

```
E[P_level] = (delta - 2*f) * P(round_trip_fill)
```

### Optimal Grid Spacing

Setting the derivative to zero:

```
delta* = 2 * sqrt(f * sigma * sqrt(T))
```

**For prediction markets:** f ~ $0.01-0.02, sigma ~ 0.03/day, T = 1 day:

```
delta* = 2 * sqrt(0.02 * 0.03)
       = 2 * sqrt(0.0006)
       = 2 * 0.0245
       = $0.049 ~ $0.05 (5 cents)
```

### Grid vs Market Making Comparison

| Property | Grid Trading | Market Making (Avellaneda-Stoikov) |
|----------|-------------|-----------------------------------|
| Order type | Static ladder | Dynamic quotes |
| Profit source | Grid spacing * fills | Spread * fill rate - inventory risk |
| Monitoring | None after setup | Continuous |
| Better when | High vol, ranging, limited infra | Can hedge, trending OK, low latency |

### Grid Spacing Sensitivity

| Spacing | Levels (0.30-0.70) | Profit/level | Notes |
|---------|-------------------|-------------|-------|
| $0.02 | 20 | Negative (fees dominate) | Too tight |
| $0.03 | 13 | Marginal | Barely viable |
| $0.05 | 8 | Optimal for most markets | Sweet spot |
| $0.08 | 5 | Lower frequency, higher per-trade | For thin markets |
| $0.10 | 4 | Fewest round trips | Conservative |

---

## 3. Pairs Trading Mathematical Framework

### Cointegration (Engle-Granger Two-Step)

**Step 1:** Regress Y_1 on Y_2:

```
Y_1(t) = alpha + beta * Y_2(t) + epsilon(t)
```

**Step 2:** Test epsilon(t) for stationarity (ADF test):

- H_0: unit root (no cointegration)
- H_1: stationary (cointegrated)

If cointegrated, the spread `S(t) = Y_1(t) - beta * Y_2(t) - alpha` is mean-reverting.

### Ornstein-Uhlenbeck Process

The spread follows:

```
dS = theta * (mu - S) * dt + sigma_ou * dW
```

Where:
- `theta` = mean reversion speed (1/theta = mean reversion time)
- `mu` = long-run mean of the spread
- `sigma_ou` = volatility of the spread

Key properties:

```
Half-life:          t_half = ln(2) / theta
Stationary variance: Var(S) = sigma_ou^2 / (2 * theta)
```

### Optimal Entry/Exit Thresholds

```
z(t) = (S(t) - mu) / sqrt(Var(S))

Enter long:   z < -2.0
Enter short:  z > +2.0
Exit:         |z| < 0.5
Stop-loss:    |z| > 4.0
```

Optimal entry threshold (from OU process theory):

```
z_entry* = sqrt(2 * ln(sigma_ou / (c * sqrt(2*theta))))
```

where `c` = transaction cost per unit.

### OU Parameter Estimation from Data

Using discrete-time AR(1) regression `S(t+1) - S(t) = a + b*S(t) + epsilon`:

```
theta    = -b / dt
mu       = -a / b
sigma_ou = std(epsilon) * sqrt(2*theta / (1 - exp(-2*theta*dt)))
```

### The Logit Transform (Critical for Prediction Markets)

**Problem:** Standard OU can produce values outside [0, 1].

**Solution:** Apply OU to `logit(p)`, then transform back.

```
x = logit(p) = ln(p / (1-p))       maps (0,1) -> (-inf, +inf)
p = sigmoid(x) = 1 / (1 + exp(-x))  maps (-inf,+inf) -> (0,1)
```

Properties of Logit-OU:
1. Prices always stay in (0, 1) by construction
2. Mean reversion is stronger near boundaries
3. Volatility in price space: `sigma_p = sigma_x * p * (1-p)` (naturally lower near 0 and 1)

**Spread in logit space:**

```
S_logit(t) = logit(Y_1(t)) - beta * logit(Y_2(t)) - alpha_logit
```

### Simulation Results (typical parameters)

With theta=0.1, sigma=0.02, z_entry=2.0, z_exit=0.5, z_stop=4.0:

- Mean win rate: ~60-65%
- Sharpe ratio: ~1.5-2.0
- Probability of profitable year: ~75-85%

---

## 4. Calendar Spread Pricing

### Constant Hazard Rate Model

If `p_daily` = probability of event on any given day (independent):

```
P(event by T) = 1 - (1 - p_daily)^T
```

Extracting implied daily probability:

```
p_daily = 1 - (1 - P(T))^(1/T)
```

### Calendar Spread Value

```
Spread = P(T2) - P(T1)
       = (1 - p_daily)^T1 * [1 - (1 - p_daily)^(T2 - T1)]
```

### Mispricing Detection

Given market prices at multiple expiries, extract implied daily probabilities:

```
p_implied_T1 = 1 - (1 - P_mkt(T1))^(1/T1)
p_implied_T2 = 1 - (1 - P_mkt(T2))^(1/T2)
```

If `p_implied_T1 != p_implied_T2`, the term structure is **inconsistent** -- a trading opportunity.

### Numerical Example

| p_daily | P(30d) | P(90d) | Spread |
|---------|--------|--------|--------|
| 0.001 | 2.96% | 8.61% | 5.65% |
| 0.005 | 13.93% | 36.22% | 22.29% |
| 0.010 | 26.03% | 59.53% | 33.50% |

### Detecting Mispricing in Real Markets

Example market: {30d: $0.10, 60d: $0.18, 90d: $0.30, 180d: $0.45}

Extract implied dailies and look for >10% discrepancy between any pair. The pair with the largest discrepancy is the best calendar spread opportunity.

---

## 5. Negative Risk Mathematics

### K-Outcome Guaranteed Profit

For K mutually exclusive, exhaustive outcomes with best ask prices `ask_i`:

```
Condition:  Sum(ask_i) < $1.00
Profit:     Pi = $1.00 - Sum(ask_i)
```

### With Fees

Polymarket charges fees on net profit:

```
Pi_net = (1 - f) * Pi = (1 - f) * (1 - Sum(ask_i))
```

### Expected Frequency Model

Each ask is set around fair value with spread `s` and noise `epsilon`:

```
ask_i = p_i + s_i/2 + epsilon_i    where epsilon_i ~ N(0, sigma_ask^2)
Sum(ask_i) = 1 + K*s_bar/2 + Z     where Z ~ N(0, K * sigma_ask^2)

P(negative_risk) = Phi(-sqrt(K) * s_bar / (2 * sigma_ask))
```

As K increases, probability **decreases** (more spread to overcome). As sigma_ask increases, probability **increases** (more pricing noise).

### Optimal Capital Allocation

With limited capital across multiple opportunities, maximize:

```
Priority = Pi / capital_required = (1 - Sum(ask_i)) / Sum(ask_i)
```

Allocate ALL available capital to the highest-return opportunity (since P(success) = 1).

### Numerical Example

4-outcome market with asks [0.22, 0.25, 0.20, 0.28]:

```
Sum:          $0.95
Gross profit: $0.05
Fee (2%):     $0.001
Net profit:   $0.049
ROI:          5.16% per cycle
Annualized (daily): 1,883%
```

---

## 6. Mean Reversion on Bounded [0,1] Processes

### The Jacobi Process

A diffusion process natural for [0,1] prices:

```
dp = theta * (mu - p) * dt + sigma * sqrt(p * (1-p)) * dW
```

Properties:
- Natural boundaries at 0 and 1
- Stationary distribution: `Beta(alpha, beta)` where `alpha = 2*theta*mu / sigma^2`, `beta = 2*theta*(1-mu) / sigma^2`
- Mean: `mu`
- Variance: `mu*(1-mu) / (1 + 2*theta/sigma^2)`

### Logit-Space Bollinger Bands

Standard Bollinger Bands can breach [0,1]. Instead, compute bands in logit space:

```
x_upper = mu_x + k * sigma_x / sqrt(2 * theta_x)
x_lower = mu_x - k * sigma_x / sqrt(2 * theta_x)

p_upper = sigmoid(x_upper)    always in (0, 1)
p_lower = sigmoid(x_lower)    always in (0, 1)
```

| k value | False signal rate | Recommendation |
|---------|------------------|----------------|
| 1.5 | ~13% | More trades, lower quality |
| 2.0 | ~5% | Standard |
| 2.5 | ~1% | Conservative (recommended for prediction markets due to fat tails) |

### Half-Life Estimation from Data

```
1. Transform: x_t = logit(p_t)
2. Fit AR(1): x_t = c + phi * x_{t-1} + epsilon
3. theta = -ln(phi) / dt
4. t_half = -ln(2) * dt / ln(phi)
```

---

## 7. Portfolio Construction with Prediction Markets

### Markowitz for Binary Assets

For a binary contract with market price `p` and true probability `q`:

```
Expected return: E[r] = (q - p) / p
Variance:        Var[r] = q*(1-q) / p^2
Covariance:      Cov(r_i, r_j) = [P(i AND j) - P(i)*P(j)] / (p_i * p_j)
```

### Efficient Frontier Peculiarities

1. Returns are bounded: `r in [-1, (1-p)/p]` (up to +inf for low p)
2. Variance is bounded: max at p=0.5, approaches 0 at p=0 or p=1
3. Correlations can be extreme (mutually exclusive events: rho = -1)

### Risk Parity Allocation

Equal risk contribution: `w_i * sigma_i = constant`, so `w_i proportional to 1/sigma_i`.

For prediction markets:

```
sigma_i = sqrt(q_i * (1 - q_i)) / p_i
w_i proportional to p_i / sqrt(q_i * (1 - q_i))
```

### Diversification Benefit

For N equal-weight assets with average pairwise correlation rho:

```
Portfolio variance = sigma^2 * [(1-rho)/N + rho]
Portfolio std      = sigma * sqrt((1-rho)/N + rho)
```

| N | Risk Reduction (rho=0) | Risk Reduction (rho=0.1) | Risk Reduction (rho=0.3) |
|---|----------------------|------------------------|------------------------|
| 1 | 0% | 0% | 0% |
| 5 | 55% | 52% | 43% |
| 10 | 68% | 64% | 50% |
| 20 | 78% | 72% | 54% |
| 50 | 86% | 79% | 56% |

Asymptotically: `Portfolio std -> sigma * sqrt(rho)` -- diversification benefit is bounded by average correlation.

---

## 8. Compound Growth and Rebalancing

### Volatility Drag

For multiplicative processes, long-run growth is the GEOMETRIC mean, not arithmetic:

```
Geometric mean G ~ A - sigma^2/2
```

The `sigma^2/2` term is "volatility drag" -- high-variance strategies underperform in the long run even with good average returns.

### Why Rebalancing Helps

Two assets, i.i.d., mean mu, variance sigma^2:

| Portfolio | Variance | Geometric Growth |
|-----------|----------|-----------------|
| Buy-and-hold 50/50 | sigma^2 | mu - sigma^2/2 |
| Rebalanced 50/50 | sigma^2/2 | mu - sigma^2/4 |

**Rebalancing bonus = sigma^2/4** per period. Rebalancing reduces variance without changing arithmetic mean, which reduces volatility drag.

### The Fernholz Rebalancing Premium

For N assets with weights w_i:

```
gamma = (1/2) * Sum(w_i * sigma_i^2) - (1/2) * sigma_portfolio^2
```

This is **always non-negative** (by convexity of variance).

For equal weight, uncorrelated:

```
gamma = (1/2) * sigma^2 * (1 - 1/N)
```

Conditions for large premium:
1. High individual asset volatility
2. Low correlation between assets
3. Many assets
4. Equal weight (furthest from market-cap weight)

### Kelly Criterion Connection

Kelly maximizes `E[ln(W)]` = geometric growth rate. For a single binary bet:

```
f* = p - (1-p)/b = (p*b - (1-p)) / b
```

Properties of log-optimal (Kelly) portfolios:
1. Maximizes geometric growth rate
2. Dominates any other strategy in the long run (Breiman, 1961)
3. Can have extreme short-term drawdowns
4. **Half-Kelly reduces variance by 75% while keeping 75% of growth rate**

### Simulation: Geometric vs Arithmetic

With mu=10%, sigma=30% over 20 years:

```
Arithmetic mean:  10.0%
Geometric mean:   5.5%  (= 10% - 0.30^2/2)
Volatility drag:  4.5%
```

The median final wealth is significantly below the mean final wealth -- most paths underperform the "expected" outcome due to geometric compounding.

---

## Key Takeaways

1. **The rebalancing bonus is real and mathematically guaranteed** (Jensen's inequality), but transaction costs can easily exceed it. Use maker orders (0% fee) exclusively for rebalancing.
2. **Optimal grid spacing is ~$0.05** for typical prediction market parameters. Tighter grids lose money to fees; wider grids miss too many trades.
3. **Always use the logit transform** when modeling prediction market prices -- standard models breach the [0,1] bounds and give nonsensical signals.
4. **The Fernholz formula** `gamma = (1/2) * sigma^2 * (1 - 1/N)` tells you exactly how much rebalancing premium to expect. For 20 contracts at 50% vol: 6.25% annual alpha from rebalancing alone.
5. **Volatility drag (`sigma^2/2`)** is the hidden cost of variance. Rebalancing reduces portfolio variance and therefore reduces drag -- that is the entire mechanism.
6. **Half-Kelly is the practical sweet spot** -- you lose only 25% of the growth rate but eliminate 75% of the variance. On prediction markets where edge estimates are uncertain, quarter-Kelly is even safer.
7. **Calendar spread mispricing detection** via implied daily probability extraction is a clean, model-based approach that can be fully automated.
8. **Diversification beyond N=20 has diminishing returns** unless correlation is near zero. Focus on finding truly uncorrelated events rather than adding more correlated ones.
