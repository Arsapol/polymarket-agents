# Quantitative Mathematical Frameworks for Prediction Markets (March 2026)

> **TL;DR:** Seven math-driven strategies for prediction markets, ranked by the durability of their mathematical moat. The core thesis: speed decays, capital gets copied, but superior probability estimation and portfolio construction compound permanently. Best starting point: Diversified Kelly Portfolio + Cross-Market Probability Extraction (Months 1-2), then layer on Bayesian live-event trading and Avellaneda-Stoikov market making. Target Sharpe: 2.0-4.0 on a diversified portfolio.

---

## Strategy 1: Diversified Kelly Portfolio

### Core Insight

A single Kelly bet is volatile. A portfolio of 50+ uncorrelated Kelly-sized bets converges to the growth-optimal portfolio with dramatically reduced variance. Sharpe ratio improves by `sqrt(N)`.

### Single-Asset Kelly Criterion

```
f* = (b * p - q) / b

where:
  f* = fraction of bankroll to wager
  b  = net odds (payout per $1 wagered, minus 1)
  p  = true probability of winning
  q  = 1 - p
```

**Numerical Example:**
- Market price = $0.40, your estimate p = 0.50
- Payout: b = (1/0.40 - 1) = 1.5
- Kelly: f\* = (1.5 * 0.50 - 0.50) / 1.5 = **33.3% of bankroll**

### Multi-Asset Kelly

For N correlated assets, Kelly becomes constrained optimization:

```
f* = Sigma^{-1} * mu

where:
  f*         = vector of optimal fractions [f1, f2, ..., fN]
  Sigma^{-1} = inverse of the covariance matrix of returns
  mu         = vector of expected excess returns

Constrained form:
  maximize  E[log(1 + f^T * r)]
  subject to  sum(f_i) <= 1,  f_i >= 0
```

Solve with `scipy.optimize.minimize(method='SLSQP')` or `cvxpy`.

### Fractional Kelly (Critical for Practice)

Full Kelly has ~50% drawdowns. Use fractional Kelly:

```
f_practical = alpha * f_kelly

Recommended alpha = 0.25  (quarter-Kelly)
```

**Why quarter-Kelly?** In prediction markets, your edge estimate has high uncertainty. If your true edge is half what you think, quarter-Kelly still grows; full-Kelly would destroy capital. Half-Kelly sacrifices 25% of growth for ~50% less drawdown.

### Bayesian Kelly (Handling Estimation Uncertainty)

Kelly assumes you know `p` exactly. You do not.

```
f_bayesian = E_posterior[f*(p)] = integral of f*(p) * posterior(p) dp

Practical approach:
  Use Beta(alpha, beta) posterior for each binary market.
  f_bayesian is typically 30-60% of naive f_kelly.
```

Implementation: `scipy.stats.beta` for posterior, numerical integration for `f_bayesian`.

### Diversification Benefit

| Metric | Single Bet | 50 Uncorrelated Bets |
|---|---|---|
| Sharpe ratio | ~0.5 | ~3.5 (improved by sqrt(50)) |
| Max drawdown | ~50% | ~7% (shrinks by ~7x) |
| Annual growth | 15-40% | 15-40% (same, but smoother) |

**Critical caveat:** Prediction market bets resolve to 0 or 1 (Bernoulli), not Gaussian. The log-wealth framework still applies, but the return distribution is discrete.

### Portfolio Construction Steps

1. Estimate true probability `p_i` for each market
2. Compute edge: `edge_i = p_i - market_price_i` (for YES)
3. Filter: only trade where `|edge_i| > 5 cents` after fees
4. Compute Kelly fraction, apply 0.25x multiplier
5. Check correlation matrix (e.g., "Trump wins" and "Republican wins" are correlated)
6. Solve multi-asset Kelly via convex optimization
7. Rebalance when prices move > 3 cents or new info arrives

### Realistic Performance

- Per-bet edge: 2-8 cents on well-researched markets (after fees)
- Simultaneous positions: 20-80 across categories
- Annual growth: 15-40% with quarter-Kelly diversified
- Sharpe: 1.5-3.0

---

## Strategy 2: Real-Time Bayesian Probability Updating

### Core Insight

During live events (elections, sports, earnings), new information arrives continuously. The trader who updates their probability model fastest captures edge from the slow-updating market.

### Bayes' Theorem (Sequential Form)

```
P(H|D) = P(D|H) * P(H) / P(D)

Sequential update:
  posterior_t = likelihood(data_t) * posterior_{t-1} / normalizer
```

### Conjugate Priors for Fast Updates

| Data Type | Conjugate Prior | Update Rule |
|---|---|---|
| Binary outcomes | Beta-Binomial | Beta(alpha + successes, beta + failures) |
| Count data | Gamma-Poisson | Gamma(alpha + sum(x_i), beta + n) |
| Continuous | Normal-Normal | mu_post = (mu_prior/sigma_prior^2 + sum(x_i)/sigma_data^2) / (1/sigma_prior^2 + n/sigma_data^2) |

Advantage: Conjugate priors allow O(1) updates -- no MCMC needed in real-time.

### Election Night Example

```
Setup: Candidate A vs B. Market at 60/40.
Prior: P(A wins) = 0.60

Each county result:
  data   = County X reports A got 55%, expected was 52%
  swing  = actual_margin - expected_margin = +3%
  update = Adjust state estimate: state_margin += county_weight * swing
  model  = Hierarchical Bayesian with state + national parameters

Speed advantage: Market takes 2-10 minutes to incorporate county results.
                 Your model updates in milliseconds.
```

### Sports Live Model

```
P(win | state) = logistic(beta_0 + beta_1 * margin + beta_2 * time
                          + beta_3 * pace + beta_4 * team_strength + ...)

Training data: 10+ years of play-by-play with known outcomes
Real-time: Every possession changes state vector. Re-evaluate P(win) instantly.

Example: Your model says 42% but market says 35%. Buy at $0.35.
```

### Particle Filter (Complex State Spaces)

When conjugate priors do not exist:

1. Initialize N particles (e.g., 10,000 possible election outcomes)
2. As data arrives, reweight particles by likelihood
3. Resample proportional to weights
4. Estimate probability as fraction of particles where hypothesis is true

Implementation: NumPy vectorized operations. 10,000 particles update in < 10ms.

### Edge Estimates by Domain

| Domain | Edge/Update | Trades/Event | Profit/Event |
|---|---|---|---|
| Elections | 5-15 cents | 5-20 per night | $500-$5,000 |
| Sports | 2-5 cents | 10-50 per game | $50-$500 |
| Crypto price | 0.5-2 cents | High freq | Speed-dependent |
| Economic data (CPI, NFP) | 3-10 cents | 5-15 per release | $200-$2,000 |

---

## Strategy 3: Avellaneda-Stoikov Optimal Market Making

### Core Insight

Market making on Polymarket has 0% maker fees plus rebates. The math of optimal quoting is well-studied and directly applicable.

### Reservation Price

```
r(s, q, t) = s - q * gamma * sigma^2 * (T - t)

where:
  s     = current mid-price (fair value)
  q     = current inventory (+ = long, - = short)
  gamma = risk aversion parameter
  sigma = volatility of the contract
  T     = terminal time (expiry)
  t     = current time
```

**Interpretation:** When long (q > 0), your reservation price is BELOW mid -- you are willing to sell cheaper to reduce inventory risk. When short, above mid.

### Optimal Spread

```
delta(t) = gamma * sigma^2 * (T - t) + (2/gamma) * ln(1 + gamma/kappa)

where:
  delta = half-spread (distance from reservation price to quote)
  kappa = order arrival rate (Poisson parameter)
```

Spread widens with volatility (more risk) and narrows with order flow (more opportunities).

### Optimal Quotes

```
bid = r(s, q, t) - delta(t)
ask = r(s, q, t) + delta(t)
```

Quotes are centered on reservation price (not mid-price), skewed by inventory.

### Prediction Market Adaptations

- **Bounded prices:** Prices in [0, 1]. Clip quotes: `r_adapted = clip(s - q*gamma*sigma^2*(T-t), 0.01, 0.99)`
- **Binary settlement:** At expiry, price jumps to 0 or 1. Widen spreads dramatically as T approaches.
- **Discrete ticks:** Polymarket tick = $0.01. Discretize continuous formulas.
- **Unified book:** Quoting YES bid at `p` = quoting NO ask at `1-p`. Manage one side only.

### Adverse Selection (The #1 Risk)

```
Glosten-Milgrom condition:
  spread >= 2 * P(informed) * E[information_value]

Detection:
  Track fill rate asymmetry.
  If bids fill 70% but asks only 30% => informed sellers picking you off.

Response:
  Widen spread, bias quotes, or stop quoting temporarily.
```

### Realistic Performance

| Metric | Value |
|---|---|
| Gross spread capture | 1-3 cents per round trip |
| Adverse selection cost | 0.5-1.5 cents per round trip |
| Net edge | 0.5-2 cents per round trip |
| Daily volume | 50-200 round trips |
| Daily PnL | $25-$400 |
| Sharpe ratio | 2-5 |
| Key risk | Tail events wipe weeks of profits |

---

## Strategy 4: Statistical Signal Detection (Mean Reversion vs Momentum)

### Core Insight

Prediction market prices sometimes overreact (mean-revert) and sometimes underreact (momentum). Detecting which regime you are in is a pure statistics problem.

### Mean Reversion Detection

**Ornstein-Uhlenbeck Process:**

```
dX_t = theta * (mu - X_t) * dt + sigma * dW_t

Estimation: theta_hat = -ln(rho) / dt   (rho = AR(1) coefficient)
Half-life:  t_half = ln(2) / theta
```

If half-life < your holding period, mean reversion is tradeable.

**Augmented Dickey-Fuller Test:**

```
delta_p_t = alpha + beta * p_{t-1} + sum(gamma_i * delta_p_{t-i}) + epsilon_t

H0: beta = 0 (random walk, no mean reversion)
Reject if t-stat < critical value => evidence of mean reversion
Implementation: statsmodels.tsa.stattools.adfuller(prices)
```

**Hurst Exponent:**

```
E[R(n)/S(n)] = C * n^H

H < 0.5  =>  Mean-reverting (anti-persistent)
H = 0.5  =>  Random walk (no edge)
H > 0.5  =>  Trending (persistent)

Typical for prediction markets: H ~ 0.45-0.55
```

**Variance Ratio Test:**

```
VR(k) = Var(r_t(k)) / (k * Var(r_t(1)))

VR < 1  =>  Mean reversion
VR = 1  =>  Random walk
VR > 1  =>  Momentum

Test at multiple horizons k = [2, 5, 10, 20] to find the reversion timescale.
```

### Momentum Detection

**Autocorrelation:**

```
rho(k) = Cov(r_t, r_{t-k}) / Var(r_t)

Positive rho => momentum
Negative rho => mean reversion

Significance: Ljung-Box test
  Q = n(n+2) * sum(rho_k^2 / (n-k))
  Under H0: Q ~ chi^2(K)
```

### Regime Detection with Hidden Markov Models

```
Two-state HMM:
  State 0 = mean-reverting  (phi < 0)
  State 1 = trending         (phi > 0)

r_t = mu_{S_t} + phi_{S_t} * r_{t-1} + sigma_{S_t} * epsilon_t

Implementation: hmmlearn.hmm.GaussianHMM(n_components=2)
Decision: When P(mean_reverting) > 0.7, use MR strategy. Otherwise, momentum.
```

### When Each Regime Occurs

| Mean Reversion | Momentum |
|---|---|
| Long time to resolution | Close to resolution |
| Low news flow | Breaking news cascade |
| Price near 50% | Thin order books (feedback loops) |
| After viral social media spike | Primary results arriving |
| Multi-outcome markets (prices sum to 1) | Price crossing 30%/50%/70% thresholds |

### Trading Signals

```
Mean Reversion:
  z = (price - moving_avg) / rolling_std
  Entry: z < -2.0 (buy) or z > +2.0 (sell)
  Exit:  |z| < 0.5

Momentum:
  ROC = (price_t - price_{t-k}) / price_{t-k}
  Entry: price breaks Bollinger upper band + volume confirms
  Exit:  price reverses by 1.5 * ATR

Combined (Regime-Weighted):
  Weight = P(mean_reverting) from HMM
  Position = weight * MR_signal + (1 - weight) * momentum_signal
```

---

## Strategy 5: Cross-Market Implied Probability Disaggregation

### Core Insight

Different markets (sportsbooks, prediction markets, options) express the same event probability differently. Converting everything to a common probability space reveals mathematical arbitrage.

### Implied Probability Extraction

| Source | Formula |
|---|---|
| Decimal odds | `p = 1 / decimal_odds` |
| American odds (+) | `p = 100 / (odds + 100)` |
| American odds (-) | `p = |odds| / (|odds| + 100)` |
| Prediction market | `p = share_price` (direct) |
| Options (binary) | `p = N(d2)` under Black-Scholes |

### Removing the Vig (Overround)

**Basic method:**
```
p_true_i = p_raw_i / sum(p_raw_j)
```

**Shin method** (accounts for informed trading):
```
p_true_i = (sqrt(z^2 + 4*(1-z)*p_raw_i^2/n) - z) / (2*(1-z))

where z = overround - 1 = sum(p_raw) - 1
```

**Power method** (Buchdahl):
```
Solve: sum_i(p_raw_i^k) = 1 for k
Then:  p_true_i = p_raw_i^k

Implementation: scipy.optimize.brentq to find k
```

### Negative Risk Arbitrage

In multi-outcome markets, sometimes you can buy shares across all outcomes for less than the guaranteed payout:

```
Condition: sum(price_i) < 1.00 for mutually exclusive, exhaustive outcomes

Example: 3-candidate race
  A = $0.45, B = $0.35, C = $0.18
  Sum = $0.98
  Buy all three => guaranteed $1.00 payout
  Profit = $0.02 - fees
```

### Related-Event Statistical Arbitrage

```
P(R_wins) = P(R_wins | T_nom) * P(T_nom) + P(R_wins | not_T_nom) * P(not_T_nom)

Three markets, one equation.
If it does not balance => arbitrage.
Edge: 2-8 cents, more durable because it requires math to detect.
```

### Options-Implied Probabilities

**Breeden-Litzenberger:**
```
f(K) = e^{rT} * d^2C/dK^2

Butterfly approximation:
f(K) ~ e^{rT} * (C(K-dK) - 2*C(K) + C(K+dK)) / dK^2
```

Cross-reference with prediction market prices. If they disagree by > 3%, trade both.

---

## Strategy 6: Volatility Surface Modeling and Trading

### Core Insight

If you can model volatility more accurately than the market implies, you can systematically buy cheap vol and sell expensive vol.

### Implied vs Realized Volatility

```
Variance Risk Premium (VRP):
  VRP = sigma_implied^2 - E[sigma_realized^2]

Historically positive ~80% of the time (implied > realized).

Trade: If IV >> your forecast of RV, sell options.
       If IV << your forecast, buy options.
```

### Volatility Forecasting Models

**GARCH(1,1):**
```
sigma_t^2 = omega + alpha * epsilon_{t-1}^2 + beta * sigma_{t-1}^2

Typical: alpha = 0.05-0.15, beta = 0.80-0.95
         alpha + beta < 1 for stationarity

Forecast: sigma_{t+h}^2 = omega/(1-a-b) + (a+b)^h * (sigma_t^2 - omega/(1-a-b))

Implementation: arch_model(returns, vol='Garch', p=1, q=1)
```

**EGARCH** (captures leverage effect):
```
ln(sigma_t^2) = omega + alpha*(|z_{t-1}| - E|z|) + gamma*z_{t-1} + beta*ln(sigma_{t-1}^2)
```

**Heston Stochastic Volatility:**
```
dS = mu*S*dt + sqrt(V)*S*dW_1
dV = kappa*(theta - V)*dt + xi*sqrt(V)*dW_2
corr(dW_1, dW_2) = rho   (typically -0.7 for equities)

Parameters:
  kappa = speed of vol mean reversion
  theta = long-run variance level
  xi    = vol of vol
  rho   = price-vol correlation
```

**Rough Volatility (Cutting Edge):**
```
Rough Bergomi:
  dS = sqrt(V_t)*S*dW
  V_t = xi_0(t) * exp(eta*W_t^H - eta^2*t^{2H}/2)

where H ~ 0.1 (Hurst exponent, much less than 0.5)

Implication: Vol has rougher paths than assumed by GARCH/Heston.
Better fits the short-dated smile (steep skew for short expiries).
```

### Prediction Market Application

```
Binary option vega:
  Vega = phi(d2) * sqrt(T) / (S * sigma)

5-min BTC contracts on Polymarket:
  Extract implied vol from price p and time T
  Compare to your GARCH forecast of 5-min BTC vol
  If market implies higher vol => sell (collect premium)
  If market implies lower vol => buy
```

---

## Strategy 7: Cross-Asset Correlation Arbitrage

### Core Insight

When event A on Polymarket is correlated with asset B on Binance, their prices should move together. When the relationship breaks, trade the divergence.

### Cointegration Testing

```
Engle-Granger:
  Step 1: Regress Y_t = alpha + beta * X_t + epsilon_t
  Step 2: Test epsilon_t for stationarity (ADF test)
  If stationary => cointegrated => deviations are temporary

Implementation: statsmodels.tsa.stattools.coint(y, x)
```

### Pairs Trading Framework

```
spread   = Y_t - beta * X_t - alpha
z_score  = (spread - mean(spread)) / std(spread)

Entry: |z_score| > 2.0
Exit:  |z_score| < 0.5

Position:
  z positive => Short Y (Polymarket YES), Long X (hedge)
  z negative => Long Y, Short X
```

### Kalman Filter for Dynamic Hedge Ratio

The relationship changes over time. Static beta is wrong.

```
State equation:       beta_t = beta_{t-1} + w_t   (random walk)
Observation equation: Y_t = alpha_t + beta_t * X_t + v_t

Standard Kalman recursion outputs time-varying beta_t.
Critical for prediction markets where the relationship
strengthens as event approaches.

Implementation: pykalman.KalmanFilter
```

### Tradeable Correlation Pairs

| Polymarket Contract | Hedge Instrument | Mechanism | Expected Beta |
|---|---|---|---|
| BTC above $X by date | BTC spot/perp on Binance | Direct price link | 0.005-0.02 per $1k move |
| Fed cuts rate in meeting X | 2yr Treasury futures | Rate expectation | Derived from duration |
| CPI above X% | TIPS vs nominal Treasury spread | Inflation expectation | 0.5-0.8 |
| Candidate X wins | Sector ETFs benefiting from X's policies | Policy impact | 0.2-0.5 |

### Copula Modeling (Tail Dependence)

```
Gaussian copula: C(u,v) = Phi_2(Phi^{-1}(u), Phi^{-1}(v); rho)
  Simple but misses tail dependence.

t-copula: Captures fat tails (assets become more correlated in crises).
Clayton copula: Models lower tail dependence (crash-together effect).

Implementation: copulae library in Python
Use: When in the tail of the copula (extreme joint move), signal is stronger.
```

---

## Meta-Analysis: Strategy Ranking by Math Moat

| Rank | Strategy | Math Moat | Key Technique |
|---|---|---|---|
| 1 | Bayesian Updating (Live Events) | HIGHEST | Hierarchical models, particle filters |
| 2 | Volatility Arbitrage | HIGH | Stochastic calculus, GARCH/Heston/rough vol |
| 3 | Multi-Market Correlation | HIGH | Cointegration, Kalman filters, copulas |
| 4 | Kelly Portfolio | MEDIUM-HIGH | Multi-asset optimization with estimation uncertainty |
| 5 | Cross-Market Probability Extraction | MEDIUM-HIGH | Shin method, Breeden-Litzenberger |
| 6 | Market Making (Avellaneda-Stoikov) | MEDIUM | Well-studied but implementation is the moat |
| 7 | Mean Reversion vs Momentum | MEDIUM | Standard time series; moat is in regime detection |

## Recommended Implementation Order

| Phase | Months | Strategy | Why |
|---|---|---|---|
| 1 | 1-2 | Kelly Portfolio + Cross-Market Probability | Foundation of everything else |
| 2 | 2-4 | Bayesian Updating for Live Events | Largest per-event edge |
| 3 | 3-5 | Market Making on Polymarket | Use your probability models as fair value |
| 4 | 4-6 | Mean Reversion / Momentum Signals | Improves timing of Kelly positions |
| 5 | 5-8 | Multi-Market Correlation Trading | Requires capital on multiple platforms |
| 6 | 6-12 | Volatility Arbitrage | Most mathematically demanding |

## Combined Portfolio Performance Targets

| Metric | Conservative | Aggressive |
|---|---|---|
| Capital required | $10,000 | $50,000 |
| Annual return | 15-30% | 25-60% |
| Sharpe ratio | 2.0 | 4.0 |
| Max drawdown | < 15% | < 15% |
| Time investment | 10-20 hrs/week (once automated) | 20-40 hrs/week initially |
| Break-even timeline | 3-6 months of development | 3-6 months |

## Recommended Tech Stack

| Component | Tool |
|---|---|
| Language | Python 3.11+ (NumPy, SciPy, pandas, statsmodels, arch, hmmlearn, cvxpy, pykalman) |
| Data storage | TimescaleDB or InfluxDB (time series), Redis (real-time state) |
| Execution | py-clob-client (Polymarket), ccxt (exchanges), WebSocket (real-time) |
| Modeling | Jupyter (research), FastAPI (production signals) |
| Monitoring | Grafana + Prometheus (real-time PnL and risk) |
| Backtesting | vectorbt or custom event-driven backtester |

---

## Critical Warnings

1. **Estimation error is the #1 killer.** Your probability model is WRONG. Kelly sizing amplifies errors. Use fractional Kelly (0.25x).
2. **Overfitting gives false confidence.** Always hold out data for validation. Walk-forward testing only.
3. **Edge decay is real.** As prediction markets mature, mispricings shrink. Continuously develop new models.
4. **Platform risk.** Polymarket can change fees, APIs, or shut down. Never concentrate on one platform.
5. **Regulatory risk.** Prediction market legality varies by jurisdiction.
6. **Variance risk premium is NOT free money.** It is compensation for tail risk. Size accordingly.
7. **Correlation is not causation.** Series may appear cointegrated historically but diverge structurally. Use economic reasoning, not just statistics.

---

## Key Takeaways

1. **Mathematics is the only durable moat** in prediction markets. Speed decays, capital gets copied, but superior probability estimation compounds permanently.
2. **Diversified Kelly is the foundation.** 50+ uncorrelated bets with quarter-Kelly sizing achieves Sharpe 1.5-3.0 with manageable drawdowns.
3. **Bayesian updating during live events offers the highest per-event edge** because markets take minutes to process quantitative signals from county results, play-by-play data, or economic releases.
4. **Avellaneda-Stoikov market making is proven but requires adaptation** for prediction market specifics: bounded prices, binary settlement, and unified YES/NO books.
5. **Regime detection separates the profitable from the bankrupt.** Mean-reversion during a genuine trend is catastrophic. Use HMM and multiple statistical tests.
6. **Cross-market probability extraction reveals hidden arbitrage.** Most participants never de-vig sportsbook odds or cross-reference options-implied probabilities.
7. **Start with Phase 1 (Kelly + cross-market), validate, then layer complexity.** Do not jump to rough volatility models before you have a calibrated probability model.
