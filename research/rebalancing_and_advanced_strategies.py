"""
================================================================================
ADVANCED MATHEMATICAL FRAMEWORKS FOR PREDICTION MARKET STRATEGIES
================================================================================
Topics covered:
  1. Shannon's Demon / Volatility Harvesting via Rebalancing
  2. Grid Trading Mathematics
  3. Pairs Trading Mathematical Framework
  4. Calendar Spread Pricing
  5. Negative Risk Mathematics
  6. Mean Reversion on Bounded [0,1] Processes
  7. Portfolio Construction with Prediction Markets
  8. Compound Growth and Rebalancing

All formulas derived rigorously with numerical examples.
================================================================================
"""

import numpy as np
from scipy import stats, optimize
from typing import Tuple, List

np.random.seed(42)


# =============================================================================
# 1. SHANNON'S DEMON / VOLATILITY HARVESTING VIA REBALANCING
# =============================================================================
"""
THEOREM (Rebalancing Bonus / Shannon's Demon):

Consider two assets with log-returns r_1, r_2 that are i.i.d. with mean mu
and variance sigma^2. A portfolio with fixed weight w in asset 1 and (1-w)
in asset 2, rebalanced each period, earns an excess geometric growth rate
(the "rebalancing bonus") of:

    Delta_g = (1/2) * w * (1 - w) * (sigma_1^2 + sigma_2^2 - 2*rho*sigma_1*sigma_2)

For uncorrelated assets (rho=0) with equal volatility sigma:

    Delta_g = (1/2) * w * (1 - w) * 2 * sigma^2
            = w * (1 - w) * sigma^2

For the simpler single-asset case (rebalancing between a risky asset and cash):

    Delta_g approx (1/2) * w * (1 - w) * sigma^2

PROOF SKETCH:

The geometric mean return of a portfolio is:

    g = E[ln(R_p)]

For a buy-and-hold portfolio with weight w:
    g_BH = w * E[ln(R_1)] + (1 - w) * E[ln(R_2)]

For a rebalanced portfolio (using second-order Taylor expansion of ln):
    g_rebal = E[ln(w * R_1 + (1-w) * R_2)]

By Jensen's inequality, since ln is concave:
    E[ln(w*R_1 + (1-w)*R_2)] >= w*E[ln(R_1)] + (1-w)*E[ln(R_2)]

The difference (rebalancing bonus) comes from the variance reduction:
    Var(w*R_1 + (1-w)*R_2) = w^2*sigma_1^2 + (1-w)^2*sigma_2^2 + 2w(1-w)*rho*sigma_1*sigma_2
    < w*sigma_1^2 + (1-w)*sigma_2^2    (for w in (0,1))

Using the approximation g approx mu - sigma^2/2:
    g_rebal approx mu_p - Var(R_p)/2
    g_BH    approx mu_p - [w*sigma_1^2 + (1-w)*sigma_2^2]/2

    Delta_g = g_rebal - g_BH
            = (1/2) * [w*sigma_1^2 + (1-w)*sigma_2^2 - w^2*sigma_1^2 - (1-w)^2*sigma_2^2 - 2w(1-w)*rho*sigma_1*sigma_2]
            = (1/2) * [w(1-w)*sigma_1^2 + w(1-w)*sigma_2^2 - 2w(1-w)*rho*sigma_1*sigma_2]
            = (1/2) * w * (1-w) * [sigma_1^2 + sigma_2^2 - 2*rho*sigma_1*sigma_2]

QED.
"""


def rebalancing_bonus(w: float, sigma1: float, sigma2: float, rho: float = 0.0) -> float:
    """
    Compute the annualized rebalancing bonus (excess geometric growth rate).

    Parameters:
        w:      weight in asset 1
        sigma1: volatility of asset 1
        sigma2: volatility of asset 2
        rho:    correlation between assets

    Returns:
        Annualized rebalancing bonus (Delta_g)
    """
    return 0.5 * w * (1 - w) * (sigma1**2 + sigma2**2 - 2 * rho * sigma1 * sigma2)


def simulate_shannons_demon(
    n_assets: int = 20,
    n_days: int = 252,
    n_simulations: int = 10000,
    daily_vol: float = 0.03,
    daily_drift: float = 0.0,
) -> dict:
    """
    Simulate Shannon's Demon: a portfolio of n_assets uncorrelated prediction
    market positions, rebalanced daily, vs. buy-and-hold.

    Each asset: dS/S = drift*dt + sigma*dW (geometric Brownian motion)
    Prediction market daily vol ~ 3% is realistic for active markets.

    Returns dict with statistics.
    """
    weights = np.ones(n_assets) / n_assets  # equal weight

    rebal_returns = np.zeros(n_simulations)
    bh_returns = np.zeros(n_simulations)

    for sim in range(n_simulations):
        # Generate daily log-returns for each asset (uncorrelated)
        log_returns = np.random.normal(daily_drift, daily_vol, (n_days, n_assets))

        # --- Rebalanced portfolio ---
        rebal_wealth = 1.0
        for day in range(n_days):
            daily_asset_returns = np.exp(log_returns[day]) - 1  # simple returns
            port_return = np.dot(weights, daily_asset_returns)
            rebal_wealth *= (1 + port_return)

        # --- Buy and hold portfolio ---
        cumulative_log_returns = np.sum(log_returns, axis=0)  # sum across days
        final_asset_values = np.exp(cumulative_log_returns)
        bh_wealth = np.dot(weights, final_asset_values)

        rebal_returns[sim] = rebal_wealth - 1
        bh_returns[sim] = bh_wealth - 1

    # Theoretical rebalancing bonus (annualized)
    # For N equal-weight uncorrelated assets:
    # Delta_g = (1/2) * sum_i w_i * (1 - w_i) * sigma_i^2
    #         = (1/2) * N * (1/N) * (1 - 1/N) * (daily_vol^2 * 252)
    #         = (1/2) * (1 - 1/N) * annual_vol^2
    annual_vol = daily_vol * np.sqrt(252)
    theoretical_bonus = 0.5 * (1 - 1 / n_assets) * annual_vol**2

    return {
        "n_assets": n_assets,
        "n_days": n_days,
        "n_simulations": n_simulations,
        "daily_vol": daily_vol,
        "annual_vol": annual_vol,
        "mean_rebal_return": np.mean(rebal_returns),
        "mean_bh_return": np.mean(bh_returns),
        "rebalancing_premium": np.mean(rebal_returns) - np.mean(bh_returns),
        "theoretical_bonus": theoretical_bonus,
        "std_rebal": np.std(rebal_returns),
        "std_bh": np.std(bh_returns),
        "sharpe_rebal": np.mean(rebal_returns) / np.std(rebal_returns) if np.std(rebal_returns) > 0 else 0,
        "sharpe_bh": np.mean(bh_returns) / np.std(bh_returns) if np.std(bh_returns) > 0 else 0,
    }


def optimal_rebalancing_frequency(sigma: float, transaction_cost: float) -> dict:
    """
    Optimal rebalancing frequency balances the rebalancing bonus against
    transaction costs.

    MODEL:
    Let tau = rebalancing interval (in days).

    Rebalancing bonus per period:
        B(tau) = (1/2) * w * (1-w) * sigma^2 * tau

    But the bonus is realized only (252/tau) times per year, so annualized:
        B_annual = (1/2) * w * (1-w) * sigma^2 * 252
    (This is constant! The bonus accrues regardless of frequency.)

    Transaction cost per rebalance (for equal-weight portfolio of N assets):
        C(tau) approx c * E[|drift of weights|]
               approx c * sigma * sqrt(tau) * k   (where k depends on N)

    Annualized cost:
        C_annual(tau) = c * sigma * sqrt(tau) * k * (252/tau)
                      = c * sigma * k * 252 / sqrt(tau)

    Net benefit:
        Net(tau) = B_annual - C_annual(tau)
                 = (1/2) * w * (1-w) * sigma^2 * 252 - c * sigma * k * 252 / sqrt(tau)

    Maximizing over tau: Net increases with tau (costs decrease).
    BUT: with finite rebalancing, you lose some bonus. A more refined model:

    Effective bonus with interval tau:
        B_eff(tau) = (1/2) * w * (1-w) * sigma^2 * 252 * (1 - alpha * sigma^2 * tau)

    Where alpha captures the loss from price divergence between rebalances.

    Setting dNet/dtau = 0:
        tau* = [ c * k / (alpha * w * (1-w) * sigma^3) ]^(2/3)

    For prediction markets (w=0.5, equal weight):
    """
    w = 0.5
    k = 0.5  # typical weight drift coefficient
    alpha = 0.1  # bonus decay parameter

    # Optimal interval (in days)
    numerator = transaction_cost * k
    denominator = alpha * w * (1 - w) * sigma**3
    tau_star = (numerator / denominator) ** (2.0 / 3.0)

    # Net annual benefit at optimal frequency
    annual_bonus = 0.5 * w * (1 - w) * sigma**2 * 252
    annual_cost_at_optimal = transaction_cost * sigma * k * 252 / np.sqrt(tau_star)
    bonus_decay_at_optimal = annual_bonus * alpha * sigma**2 * tau_star

    return {
        "optimal_interval_days": tau_star,
        "rebalances_per_year": 252 / tau_star,
        "annual_gross_bonus": annual_bonus,
        "annual_transaction_cost": annual_cost_at_optimal,
        "annual_bonus_decay": bonus_decay_at_optimal,
        "annual_net_benefit": annual_bonus - annual_cost_at_optimal - bonus_decay_at_optimal,
    }


# =============================================================================
# 2. GRID TRADING MATHEMATICS
# =============================================================================
"""
GRID TRADING ON BINARY CONTRACTS [0, $1]:

A grid strategy places buy and sell limit orders at evenly spaced price levels.

SETUP:
    - Price range: [p_low, p_high] within [0, 1]
    - Grid spacing: delta
    - Number of grid levels: N = (p_high - p_low) / delta
    - At each level i, we have a buy order at p_i and sell at p_i + delta

EXPECTED PROFIT PER GRID LEVEL:

    E[P_level] = delta * P(both_orders_fill)

    For a random walk model of price:
        P(both_fill | price crosses level) ~ 1 - delta / (2 * sigma * sqrt(T))

    E[P_level] approx delta * [1 - delta / (2 * sigma * sqrt(T))]

OPTIMAL GRID SPACING:

    Maximize: E[P_total] = N * E[P_level]
                          = [(p_high - p_low) / delta] * delta * [1 - delta / (2*sigma*sqrt(T))]
                          = (p_high - p_low) * [1 - delta / (2*sigma*sqrt(T))]

    Wait - this says narrower grids are always better! But we must account for:
    1. Transaction costs (fee per trade)
    2. Adverse selection (filled orders that move against us)

    With fees f per trade:
        E[P_level] = (delta - 2f) * P(round_trip_fill)

    Setting d/d(delta) E[P_total] = 0:
        delta* = 2 * sqrt(f * sigma * sqrt(T))

    For prediction markets: f ~ $0.01-0.02, sigma ~ 0.03/day, T = 1 day:
        delta* = 2 * sqrt(0.02 * 0.03) = 2 * sqrt(0.0006) = 2 * 0.0245 = $0.049
        So optimal grid spacing ~ $0.05 (5 cents)
"""


def grid_trading_analysis(
    p_low: float = 0.30,
    p_high: float = 0.70,
    grid_spacing: float = 0.05,
    daily_vol: float = 0.03,
    fee_per_trade: float = 0.02,
    holding_period_days: float = 1.0,
) -> dict:
    """Analyze grid trading P&L for binary contracts."""
    n_levels = int((p_high - p_low) / grid_spacing)
    sigma_period = daily_vol * np.sqrt(holding_period_days)

    # Probability of a round-trip fill at each level
    # Using a random walk crossing model
    p_fill = max(0, 1 - grid_spacing / (2 * sigma_period))

    # Expected profit per level per period
    profit_per_level = (grid_spacing - 2 * fee_per_trade) * p_fill

    # Total expected profit
    total_profit = n_levels * profit_per_level

    # Optimal grid spacing (analytical)
    optimal_spacing = 2 * np.sqrt(fee_per_trade * sigma_period)

    return {
        "n_levels": n_levels,
        "grid_spacing": grid_spacing,
        "p_fill_per_level": p_fill,
        "profit_per_level": profit_per_level,
        "total_expected_profit": total_profit,
        "optimal_grid_spacing": optimal_spacing,
        "sigma_period": sigma_period,
    }


def grid_vs_market_making(daily_vol: float = 0.03) -> dict:
    """
    Compare grid trading to market making.

    MARKET MAKING (Avellaneda-Stoikov):
        Profit = spread * fill_rate - inventory_risk
        Optimal spread ~ gamma * sigma^2 * T + (2/gamma) * ln(1 + gamma/k)
        Requires continuous monitoring, dynamic hedging

    GRID TRADING:
        Profit = grid_spacing * fills - fees
        Static orders, no dynamic adjustment
        No inventory hedging

    Grid trading is SUPERIOR when:
    1. Volatility is high (more grid level crossings)
    2. Trend is absent (mean-reverting price)
    3. Execution infrastructure is limited (no real-time monitoring)
    4. Market is illiquid (wide spreads make MM costly)

    Market making is SUPERIOR when:
    1. You can hedge inventory risk
    2. You need to capture spread in trending markets
    3. You have low-latency infrastructure
    4. Order flow is toxic (need adverse selection protection)
    """
    # Simulate trending vs ranging market
    n_days = 252
    n_sims = 5000

    results = {}
    for regime, drift in [("ranging", 0.0), ("trending", 0.001)]:
        grid_pnl = []
        mm_pnl = []

        for _ in range(n_sims):
            prices = [0.50]
            for _ in range(n_days):
                dp = drift + daily_vol * np.random.randn()
                new_p = np.clip(prices[-1] + dp, 0.01, 0.99)
                prices = [*prices, new_p]

            # Grid P&L: count crossings of grid levels
            grid_spacing = 0.05
            grid_levels = np.arange(0.30, 0.71, grid_spacing)
            crossings = 0
            for i in range(1, len(prices)):
                for level in grid_levels:
                    if (prices[i - 1] < level <= prices[i]) or (prices[i] < level <= prices[i - 1]):
                        crossings += 1

            grid_profit = crossings * (grid_spacing - 0.02 * 2) / 2  # round trips
            grid_pnl.append(grid_profit)

            # Simplified MM P&L: spread capture minus inventory cost
            spread = 0.04
            mm_fills = crossings * 0.8  # MM fills more often (tighter)
            inventory_cost = abs(prices[-1] - 0.50) * 10  # inventory penalty
            mm_profit = mm_fills * spread / 2 - inventory_cost * 0.1
            mm_pnl.append(mm_profit)

        results[regime] = {
            "grid_mean_pnl": np.mean(grid_pnl),
            "grid_std_pnl": np.std(grid_pnl),
            "mm_mean_pnl": np.mean(mm_pnl),
            "mm_std_pnl": np.std(mm_pnl),
            "grid_sharpe": np.mean(grid_pnl) / np.std(grid_pnl) if np.std(grid_pnl) > 0 else 0,
            "mm_sharpe": np.mean(mm_pnl) / np.std(mm_pnl) if np.std(mm_pnl) > 0 else 0,
        }

    return results


# =============================================================================
# 3. PAIRS TRADING MATHEMATICAL FRAMEWORK
# =============================================================================
"""
PAIRS TRADING IN PREDICTION MARKETS:

Two prediction market contracts Y_1(t) and Y_2(t) may be cointegrated if they
relate to similar underlying events (e.g., "Will X win state A?" and "Will X
win state B?").

COINTEGRATION (Engle-Granger two-step):
    Step 1: Regress Y_1 on Y_2:
        Y_1(t) = alpha + beta * Y_2(t) + epsilon(t)

    Step 2: Test epsilon(t) for stationarity (ADF test):
        H_0: epsilon has a unit root (no cointegration)
        H_1: epsilon is stationary (cointegrated)

    If cointegrated, the spread S(t) = Y_1(t) - beta * Y_2(t) - alpha
    is mean-reverting.

ORNSTEIN-UHLENBECK PROCESS for the spread:
    dS = theta * (mu - S) * dt + sigma_ou * dW

    Where:
        theta = mean reversion speed (1/theta = mean reversion time)
        mu    = long-run mean of the spread
        sigma_ou = volatility of the spread

    Solution:
        S(t) = mu + (S(0) - mu) * exp(-theta*t) + sigma_ou * integral...

    Half-life of mean reversion:
        t_half = ln(2) / theta

    Variance of the spread (stationary):
        Var(S) = sigma_ou^2 / (2 * theta)

OPTIMAL ENTRY/EXIT for mean reversion:
    z(t) = (S(t) - mu) / sqrt(Var(S))

    Classic thresholds:
        Enter long:   z < -z_entry (typically -2.0)
        Enter short:  z > +z_entry
        Exit:         |z| < z_exit  (typically 0.5)
        Stop-loss:    |z| > z_stop  (typically 4.0)

    Optimal thresholds (from OU process):
        z_entry* = sqrt(2 * ln(sigma_ou / (c * sqrt(2*theta))))

    where c = transaction cost per unit.

LOGIT TRANSFORM for bounded [0,1] prices:
    Since prediction market prices p in (0,1), we transform:
        x = logit(p) = ln(p / (1-p))     [maps (0,1) -> (-inf, +inf)]

    Apply OU process to x:
        dx = theta * (mu_x - x) * dt + sigma_x * dW

    Transform back:
        p = sigmoid(x) = 1 / (1 + exp(-x))

    The spread in logit space:
        S_logit(t) = logit(Y_1(t)) - beta * logit(Y_2(t)) - alpha_logit
"""


def estimate_ou_parameters(spread: np.ndarray, dt: float = 1.0) -> dict:
    """
    Estimate Ornstein-Uhlenbeck parameters from a spread time series.

    Model: dS = theta*(mu - S)*dt + sigma*dW

    Using discrete-time AR(1) regression:
        S(t+1) - S(t) = a + b*S(t) + epsilon

    Then:
        theta = -b / dt
        mu = -a / b
        sigma = std(epsilon) * sqrt(2*theta / (1 - exp(-2*theta*dt)))
    """
    s_diff = np.diff(spread)
    s_lag = spread[:-1]

    # OLS regression: delta_S = a + b * S
    X = np.column_stack([np.ones_like(s_lag), s_lag])
    beta_hat = np.linalg.lstsq(X, s_diff, rcond=None)[0]
    a, b = beta_hat

    residuals = s_diff - X @ beta_hat
    sigma_resid = np.std(residuals)

    theta = -b / dt
    if theta <= 0:
        return {"theta": 0, "mu": np.mean(spread), "sigma": np.std(spread),
                "half_life": np.inf, "is_mean_reverting": False}

    mu = -a / b
    sigma_ou = sigma_resid * np.sqrt(2 * theta / (1 - np.exp(-2 * theta * dt)))

    half_life = np.log(2) / theta
    stationary_var = sigma_ou**2 / (2 * theta)

    return {
        "theta": theta,
        "mu": mu,
        "sigma": sigma_ou,
        "half_life": half_life,
        "stationary_std": np.sqrt(stationary_var),
        "is_mean_reverting": True,
    }


def pairs_trading_simulation(
    theta: float = 0.1,
    mu: float = 0.0,
    sigma: float = 0.02,
    z_entry: float = 2.0,
    z_exit: float = 0.5,
    z_stop: float = 4.0,
    n_days: int = 252,
    n_sims: int = 5000,
    transaction_cost: float = 0.01,
) -> dict:
    """Simulate pairs trading on a mean-reverting spread."""
    stationary_std = sigma / np.sqrt(2 * theta)
    dt = 1.0

    total_pnl = []
    n_trades_list = []
    win_rates = []

    for _ in range(n_sims):
        # Simulate OU process
        spread = np.zeros(n_days)
        spread[0] = np.random.normal(mu, stationary_std)

        for t in range(1, n_days):
            ds = theta * (mu - spread[t - 1]) * dt + sigma * np.random.randn() * np.sqrt(dt)
            spread[t] = spread[t - 1] + ds

        # Trading logic
        position = 0  # -1, 0, +1
        entry_price = 0
        pnl = 0
        n_trades = 0
        wins = 0

        for t in range(n_days):
            z = (spread[t] - mu) / stationary_std

            if position == 0:
                if z < -z_entry:
                    position = 1  # long spread
                    entry_price = spread[t]
                    pnl -= transaction_cost
                elif z > z_entry:
                    position = -1  # short spread
                    entry_price = spread[t]
                    pnl -= transaction_cost
            elif position == 1:
                if z > -z_exit or z < -z_stop:
                    trade_pnl = spread[t] - entry_price - transaction_cost
                    pnl += trade_pnl
                    if trade_pnl > 0:
                        wins += 1
                    n_trades += 1
                    position = 0
            elif position == -1:
                if z < z_exit or z > z_stop:
                    trade_pnl = entry_price - spread[t] - transaction_cost
                    pnl += trade_pnl
                    if trade_pnl > 0:
                        wins += 1
                    n_trades += 1
                    position = 0

        # Close any open position at end
        if position == 1:
            pnl += spread[-1] - entry_price - transaction_cost
            n_trades += 1
        elif position == -1:
            pnl += entry_price - spread[-1] - transaction_cost
            n_trades += 1

        total_pnl.append(pnl)
        n_trades_list.append(n_trades)
        win_rates.append(wins / n_trades if n_trades > 0 else 0)

    return {
        "mean_pnl": np.mean(total_pnl),
        "std_pnl": np.std(total_pnl),
        "sharpe": np.mean(total_pnl) / np.std(total_pnl) if np.std(total_pnl) > 0 else 0,
        "mean_trades": np.mean(n_trades_list),
        "mean_win_rate": np.mean(win_rates),
        "p_profitable": np.mean([p > 0 for p in total_pnl]),
        "stationary_std": stationary_std,
    }


def logit_transform_analysis():
    """
    Demonstrate why logit transform is necessary for bounded [0,1] prices.

    Problem: Standard OU process can produce values outside [0,1].
    Solution: Apply OU to logit(p), then transform back.

    logit(p) = ln(p / (1-p))
    sigmoid(x) = 1 / (1 + exp(-x))

    Properties of logit-OU:
    1. Prices stay in (0, 1) by construction
    2. Mean reversion is stronger near boundaries
    3. Volatility is naturally lower near 0 and 1
       (since dp/dx = p*(1-p), volatility in price space = sigma * p * (1-p))
    """
    n_days = 252
    theta = 0.05
    mu_logit = 0.0  # corresponds to p = 0.50
    sigma_logit = 0.3

    # Standard OU (can breach bounds)
    spread_standard = np.zeros(n_days)
    spread_standard[0] = 0.5

    # Logit-OU (always in bounds)
    logit_spread = np.zeros(n_days)
    logit_spread[0] = 0.0  # logit(0.5) = 0

    for t in range(1, n_days):
        dw = np.random.randn()

        # Standard OU
        ds = theta * (0.5 - spread_standard[t - 1]) + 0.1 * dw
        spread_standard[t] = spread_standard[t - 1] + ds

        # Logit-OU
        dx = theta * (mu_logit - logit_spread[t - 1]) + sigma_logit * dw
        logit_spread[t] = logit_spread[t - 1] + dx

    price_from_logit = 1 / (1 + np.exp(-logit_spread))

    n_breaches = np.sum((spread_standard < 0) | (spread_standard > 1))

    return {
        "standard_ou_breaches": n_breaches,
        "standard_ou_min": np.min(spread_standard),
        "standard_ou_max": np.max(spread_standard),
        "logit_ou_min_price": np.min(price_from_logit),
        "logit_ou_max_price": np.max(price_from_logit),
        "logit_ou_always_valid": bool(np.all((price_from_logit > 0) & (price_from_logit < 1))),
    }


# =============================================================================
# 4. CALENDAR SPREAD PRICING
# =============================================================================
"""
CALENDAR SPREAD IN PREDICTION MARKETS:

For an event that can occur at any time, the probability of occurrence by time T
satisfies:

    P(event by T2) >= P(event by T1)  when T2 > T1

MODEL (constant hazard rate / independent daily probability):

    If p_daily = probability of event on any given day (independent):

    P(event by T) = 1 - (1 - p_daily)^T

    This implies:
        p_daily = 1 - (1 - P(T))^(1/T)

    Calendar spread: Long T2 contract, Short T1 contract (T2 > T1)
        Value = P(T2) - P(T1)
              = (1 - p_daily)^T1 - (1 - p_daily)^T2
              = (1 - p_daily)^T1 * [1 - (1 - p_daily)^(T2-T1)]

MISPRICING DETECTION:

    If the market prices P_mkt(T1) and P_mkt(T2) are observed:

    Implied daily probability from T1:
        p_implied_1 = 1 - (1 - P_mkt(T1))^(1/T1)

    Implied daily probability from T2:
        p_implied_2 = 1 - (1 - P_mkt(T2))^(1/T2)

    If p_implied_1 != p_implied_2, the term structure is inconsistent.

    Arbitrage if P_mkt(T2) < P_mkt(T1): Buy T2, sell T1 (guaranteed profit).

    Statistical arbitrage if:
        P_mkt(T2) - P_mkt(T1) << E[P(T2) - P(T1) | model]
"""


def calendar_spread_model(p_daily: float, T1: int, T2: int) -> dict:
    """
    Model calendar spread pricing.

    Parameters:
        p_daily: daily probability of event occurring
        T1: days until near-term contract expiry
        T2: days until far-term contract expiry (T2 > T1)
    """
    P_T1 = 1 - (1 - p_daily) ** T1
    P_T2 = 1 - (1 - p_daily) ** T2

    spread_value = P_T2 - P_T1
    survival_to_T1 = (1 - p_daily) ** T1
    conditional_value = survival_to_T1 * (1 - (1 - p_daily) ** (T2 - T1))

    return {
        "P_T1": P_T1,
        "P_T2": P_T2,
        "spread_value": spread_value,
        "spread_check": conditional_value,  # should equal spread_value
        "implied_daily_from_T1": p_daily,
        "implied_daily_from_T2": p_daily,
    }


def detect_term_structure_mispricing(
    market_prices: dict,  # {T: price} mapping
) -> dict:
    """
    Detect mispricing in the term structure of prediction market contracts.

    Given market prices for different expiries, extract implied daily
    probabilities and check for inconsistencies.
    """
    maturities = sorted(market_prices.keys())
    implied_dailies = {}
    for T in maturities:
        P = market_prices[T]
        if P >= 1.0 or P <= 0.0 or T <= 0:
            implied_dailies[T] = None
            continue
        p_daily = 1 - (1 - P) ** (1 / T)
        implied_dailies[T] = p_daily

    # Check for mispricing
    mispricings = []
    valid_dailies = [(T, p) for T, p in implied_dailies.items() if p is not None]

    for i in range(len(valid_dailies)):
        for j in range(i + 1, len(valid_dailies)):
            T1, p1 = valid_dailies[i]
            T2, p2 = valid_dailies[j]
            ratio = p1 / p2 if p2 > 0 else float('inf')
            if abs(ratio - 1) > 0.1:  # >10% discrepancy
                mispricings.append({
                    "T1": T1, "T2": T2,
                    "implied_daily_T1": p1,
                    "implied_daily_T2": p2,
                    "discrepancy_pct": (ratio - 1) * 100,
                })

    # Optimal calendar spread: max discrepancy
    best_spread = None
    if mispricings:
        best_spread = max(mispricings, key=lambda x: abs(x["discrepancy_pct"]))

    return {
        "implied_dailies": implied_dailies,
        "mispricings": mispricings,
        "best_spread_opportunity": best_spread,
    }


# =============================================================================
# 5. NEGATIVE RISK MATHEMATICS
# =============================================================================
"""
NEGATIVE RISK (GUARANTEED PROFIT) IN K-OUTCOME MARKETS:

In a market with K mutually exclusive and exhaustive outcomes, exactly one
outcome will resolve to $1.00 and the rest to $0.00.

If ask_i = best ask price for outcome i:

    Condition for negative risk (arbitrage):
        Sum_{i=1}^{K} ask_i < $1.00

    Guaranteed profit:
        Pi = $1.00 - Sum_{i=1}^{K} ask_i

    Strategy: Buy 1 share of each outcome.
    Cost: Sum(ask_i) < $1.00
    Payout: exactly $1.00 regardless of outcome
    Profit: $1.00 - Sum(ask_i) > $0 (guaranteed)

WITH FEES:

    If fee rate = f (proportion of profit taken as fee):
    Cost including fees:
        C = Sum(ask_i) + f * max(0, 1 - ask_i) for each winning outcome

    Actually, Polymarket charges fees on net profit only:
        Fee = f * (payout - cost) = f * Pi

    So net profit:
        Pi_net = (1 - f) * Pi = (1 - f) * (1 - Sum(ask_i))

    Negative risk exists when:
        Sum(ask_i) < 1 - threshold

    With fees, need:
        Sum(ask_i) < 1.0 (fees don't affect the existence condition,
                           but reduce profitability)

EXPECTED FREQUENCY:

    Model: Each ask price is set by a market maker with spread s around
    fair value p_i, where Sum(p_i) = 1.

        ask_i = p_i + s_i/2 + epsilon_i

    where epsilon_i ~ N(0, sigma_ask^2) represents randomness in order placement.

    Sum(ask_i) = 1 + Sum(s_i/2) + Sum(epsilon_i)
               = 1 + K*s_bar/2 + Z

    where Z ~ N(0, K * sigma_ask^2)

    Negative risk occurs when Sum(ask_i) < 1:
        K*s_bar/2 + Z < 0
        Z < -K*s_bar/2

    P(negative_risk) = Phi(-K*s_bar / (2*sqrt(K)*sigma_ask))
                      = Phi(-sqrt(K)*s_bar / (2*sigma_ask))

    As K increases, this probability DECREASES (more outcomes = more spread sum).
    As sigma_ask increases, probability INCREASES (more pricing noise).

OPTIMAL ALLOCATION:

    With limited capital, if multiple negative risk opportunities exist:

    Priority: maximize Pi * P(success) / capital_required

    For negative risk, P(success) = 1 (guaranteed), so:
        Maximize Pi / capital_required = (1 - Sum(ask_i)) / Sum(ask_i)

    Allocate ALL available capital to the highest-return opportunity.
"""


def negative_risk_analysis(ask_prices: list, fee_rate: float = 0.02) -> dict:
    """
    Analyze negative risk opportunity in a K-outcome market.

    Parameters:
        ask_prices: list of best ask prices for each outcome
        fee_rate: fee as proportion of profit (Polymarket ~ 2%)
    """
    K = len(ask_prices)
    total_cost = sum(ask_prices)
    gross_profit = 1.0 - total_cost
    has_negative_risk = gross_profit > 0

    net_profit = (1 - fee_rate) * gross_profit if has_negative_risk else gross_profit
    roi = net_profit / total_cost if total_cost > 0 else 0

    return {
        "K_outcomes": K,
        "total_ask_sum": total_cost,
        "gross_profit": gross_profit,
        "fee": fee_rate * max(0, gross_profit),
        "net_profit": net_profit,
        "has_negative_risk": has_negative_risk,
        "roi": roi,
        "annualized_roi_if_1_day": roi * 365,
    }


def expected_negative_risk_frequency(
    K: int,
    avg_spread: float = 0.02,
    sigma_ask: float = 0.01,
    n_simulations: int = 100000,
) -> dict:
    """
    Estimate frequency of negative risk opportunities in a K-outcome market.

    Parameters:
        K: number of outcomes
        avg_spread: average bid-ask spread per outcome
        sigma_ask: standard deviation of ask price noise
    """
    # Analytical estimate
    z = -np.sqrt(K) * avg_spread / (2 * sigma_ask)
    p_analytical = stats.norm.cdf(z)

    # Simulation
    fair_values = np.random.dirichlet(np.ones(K), n_simulations)  # sum to 1
    ask_noise = np.random.normal(0, sigma_ask, (n_simulations, K))
    ask_prices = fair_values + avg_spread / 2 + ask_noise
    ask_sums = np.sum(ask_prices, axis=1)
    p_simulated = np.mean(ask_sums < 1.0)

    return {
        "K_outcomes": K,
        "avg_spread": avg_spread,
        "sigma_ask": sigma_ask,
        "p_negative_risk_analytical": p_analytical,
        "p_negative_risk_simulated": p_simulated,
        "expected_wait_markets": 1 / p_simulated if p_simulated > 0 else float('inf'),
        "mean_ask_sum": np.mean(ask_sums),
        "std_ask_sum": np.std(ask_sums),
    }


# =============================================================================
# 6. MEAN REVERSION ON BOUNDED [0,1] PROCESSES
# =============================================================================
"""
MEAN REVERSION ON BOUNDED PRICES:

Standard Ornstein-Uhlenbeck: dS = theta*(mu - S)*dt + sigma*dW
Problem: S can leave [0, 1] for prediction market prices.

SOLUTION 1: Logistic OU (Logit Transform)

    x(t) = logit(p(t)) = ln(p/(1-p))      [maps (0,1) -> R]
    dx = theta_x * (mu_x - x) * dt + sigma_x * dW
    p(t) = sigmoid(x(t)) = 1/(1 + exp(-x(t)))

    Properties:
    - p always in (0, 1)
    - Volatility in price space: sigma_p = sigma_x * p * (1-p)
      (naturally lower near boundaries)
    - Mean reversion in price space is STRONGER near 0 and 1

SOLUTION 2: Beta-distributed OU (Jacobi process)

    dp = theta * (mu - p) * dt + sigma * sqrt(p * (1-p)) * dW

    This is the Jacobi diffusion, with:
    - Natural boundaries at 0 and 1
    - Stationary distribution: Beta(alpha, beta) where:
        alpha = 2*theta*mu / sigma^2
        beta  = 2*theta*(1-mu) / sigma^2
    - Mean: mu
    - Variance: mu*(1-mu) / (1 + 2*theta/sigma^2)

HALF-LIFE ESTIMATION:

    For the logit-OU model:
        t_half = ln(2) / theta_x

    For the Jacobi process:
        t_half = ln(2) / theta

    Estimation from data (logit-OU):
        1. Transform prices: x_t = logit(p_t)
        2. Run AR(1): x_t = c + phi * x_{t-1} + epsilon_t
        3. theta = -ln(phi) / dt
        4. t_half = -ln(2) * dt / ln(phi)

BOLLINGER BANDS FOR PREDICTION MARKETS:

    Standard Bollinger: p +/- k * sigma (can breach [0,1])

    Logit-space Bollinger:
        x_upper = mu_x + k * sigma_x / sqrt(2*theta_x)
        x_lower = mu_x - k * sigma_x / sqrt(2*theta_x)

    Price-space bands:
        p_upper = sigmoid(x_upper)
        p_lower = sigmoid(x_lower)

    These bands ALWAYS stay in (0, 1) and are asymmetric around the mean.

    Optimal k for prediction markets:
        k = 2 gives ~5% false signal rate
        k = 1.5 gives ~13% false signal rate (more trades, lower quality)

    Since prediction market prices have fatter tails than Gaussian:
        Recommended k = 2.5 for conservative entry
"""


def logit_ou_estimation(prices: np.ndarray, dt: float = 1.0) -> dict:
    """
    Estimate logit-OU parameters from prediction market price series.

    Transform prices to logit space, fit AR(1), extract OU parameters.
    """
    # Clip prices to avoid logit(0) or logit(1)
    p_clipped = np.clip(prices, 0.001, 0.999)
    x = np.log(p_clipped / (1 - p_clipped))  # logit transform

    # AR(1) regression in logit space
    x_lag = x[:-1]
    x_curr = x[1:]

    X_design = np.column_stack([np.ones_like(x_lag), x_lag])
    beta_hat = np.linalg.lstsq(X_design, x_curr, rcond=None)[0]
    c, phi = beta_hat

    residuals = x_curr - X_design @ beta_hat
    sigma_resid = np.std(residuals)

    if phi >= 1 or phi <= 0:
        return {"is_mean_reverting": False, "phi": phi}

    theta = -np.log(phi) / dt
    mu_logit = c / (1 - phi)
    sigma_logit = sigma_resid * np.sqrt(-2 * np.log(phi) / (1 - phi**2))

    half_life = np.log(2) / theta
    stationary_std_logit = sigma_logit / np.sqrt(2 * theta)
    mu_price = 1 / (1 + np.exp(-mu_logit))

    return {
        "is_mean_reverting": True,
        "theta": theta,
        "mu_logit": mu_logit,
        "mu_price": mu_price,
        "sigma_logit": sigma_logit,
        "half_life_days": half_life,
        "stationary_std_logit": stationary_std_logit,
        "phi": phi,
    }


def logit_bollinger_bands(
    prices: np.ndarray,
    window: int = 20,
    k: float = 2.0,
) -> dict:
    """
    Compute Bollinger Bands in logit space for prediction market prices.

    Returns price-space bands that always stay in (0, 1).
    """
    p_clipped = np.clip(prices, 0.001, 0.999)
    x = np.log(p_clipped / (1 - p_clipped))

    # Rolling mean and std in logit space
    n = len(x)
    upper_band = np.full(n, np.nan)
    lower_band = np.full(n, np.nan)
    mid_band = np.full(n, np.nan)

    for i in range(window - 1, n):
        x_window = x[i - window + 1 : i + 1]
        mu = np.mean(x_window)
        sigma = np.std(x_window)

        mid_band[i] = 1 / (1 + np.exp(-mu))
        upper_band[i] = 1 / (1 + np.exp(-(mu + k * sigma)))
        lower_band[i] = 1 / (1 + np.exp(-(mu - k * sigma)))

    # Count signals
    valid = ~np.isnan(upper_band)
    if np.any(valid):
        touches_upper = np.sum(prices[valid] > upper_band[valid])
        touches_lower = np.sum(prices[valid] < lower_band[valid])
        signal_rate = (touches_upper + touches_lower) / np.sum(valid)
    else:
        touches_upper = touches_lower = 0
        signal_rate = 0

    return {
        "k": k,
        "window": window,
        "upper_touches": int(touches_upper),
        "lower_touches": int(touches_lower),
        "signal_rate": signal_rate,
        "bands_always_valid": bool(
            np.all(upper_band[valid] > 0) and np.all(upper_band[valid] < 1)
            and np.all(lower_band[valid] > 0) and np.all(lower_band[valid] < 1)
        ),
    }


# =============================================================================
# 7. PORTFOLIO CONSTRUCTION WITH PREDICTION MARKETS
# =============================================================================
"""
MARKOWITZ FOR BINARY ASSETS:

Standard mean-variance optimization:
    max_w  w'*mu - (lambda/2) * w'*Sigma*w
    s.t.   sum(w) = 1, w >= 0

For binary contracts with price p and probability q:
    Expected return: E[r] = (q - p) / p   (if contract resolves to $1 with prob q)
    Variance: Var[r] = q*(1-q) / p^2

    Covariance between contracts i and j:
        Cov(r_i, r_j) = [P(i AND j) - P(i)*P(j)] / (p_i * p_j)

EFFICIENT FRONTIER peculiarities:
    1. Returns are bounded: r in [-1, (1-p)/p] = [-100%, up to +inf for low p]
    2. Variance is bounded: max at p=0.5, approaches 0 at p=0 or p=1
    3. Correlations can be extreme (if events are mutually exclusive, rho = -1)

RISK PARITY:

    Equal risk contribution from each position:
        w_i * (Sigma * w)_i = w_j * (Sigma * w)_j   for all i, j

    For uncorrelated assets:
        w_i proportional to 1/sigma_i

    For prediction markets:
        sigma_i = sqrt(q_i * (1 - q_i)) / p_i

        w_i proportional to p_i / sqrt(q_i * (1 - q_i))

    Near q_i = 0.5: w_i proportional to p_i / 0.5 = 2*p_i
    Near q_i = 0 or 1: w_i proportional to p_i / ~0 -> large weight (low vol)

DIVERSIFICATION BENEFIT:

    For N uncorrelated positions with equal weight w = 1/N and equal variance sigma^2:

        Portfolio variance = sigma^2 / N
        Portfolio std = sigma / sqrt(N)

    Reduction in risk: 1 - 1/sqrt(N)

    N=4:   50% risk reduction
    N=10:  68% risk reduction
    N=20:  78% risk reduction
    N=50:  86% risk reduction
    N=100: 90% risk reduction

    With correlations (average pairwise rho):
        Portfolio variance = sigma^2 * [(1-rho)/N + rho]

    Diversification benefit is limited by average correlation.
    Asymptotically (N -> inf): Portfolio std -> sigma * sqrt(rho)
"""


def prediction_market_efficient_frontier(
    prices: np.ndarray,
    true_probs: np.ndarray,
    correlation_matrix: np.ndarray,
    n_points: int = 50,
) -> dict:
    """
    Compute the efficient frontier for a portfolio of prediction market contracts.

    Parameters:
        prices: market prices p_i for each contract
        true_probs: estimated true probabilities q_i
        correlation_matrix: pairwise correlations
    """
    n = len(prices)

    # Expected returns
    expected_returns = (true_probs - prices) / prices

    # Variance of individual contracts
    variances = true_probs * (1 - true_probs) / prices**2

    # Covariance matrix
    std_devs = np.sqrt(variances)
    cov_matrix = np.outer(std_devs, std_devs) * correlation_matrix

    # Generate efficient frontier via optimization
    target_returns = np.linspace(
        np.min(expected_returns),
        np.max(expected_returns),
        n_points,
    )

    frontier_risk = []
    frontier_return = []
    frontier_weights = []

    for target_ret in target_returns:
        # Minimize: w'*Sigma*w  subject to w'*mu = target, sum(w) = 1, w >= 0
        def objective(w):
            return w @ cov_matrix @ w

        constraints = [
            {"type": "eq", "fun": lambda w: np.sum(w) - 1},
            {"type": "eq", "fun": lambda w: w @ expected_returns - target_ret},
        ]
        bounds = [(0, 1) for _ in range(n)]
        x0 = np.ones(n) / n

        result = optimize.minimize(
            objective, x0, method="SLSQP",
            bounds=bounds, constraints=constraints,
        )

        if result.success:
            w_opt = result.x
            port_return = w_opt @ expected_returns
            port_risk = np.sqrt(w_opt @ cov_matrix @ w_opt)
            frontier_risk.append(port_risk)
            frontier_return.append(port_return)
            frontier_weights.append(w_opt.tolist())

    return {
        "individual_returns": expected_returns.tolist(),
        "individual_risks": np.sqrt(variances).tolist(),
        "frontier_risks": frontier_risk,
        "frontier_returns": frontier_return,
        "n_frontier_points": len(frontier_risk),
        "max_sharpe_idx": int(np.argmax(
            [r / s if s > 0 else 0 for r, s in zip(frontier_return, frontier_risk)]
        )) if frontier_risk else None,
    }


def risk_parity_allocation(
    prices: np.ndarray,
    true_probs: np.ndarray,
) -> dict:
    """
    Compute risk parity weights for prediction market positions.

    Equal risk contribution: w_i * sigma_i = constant
    => w_i proportional to 1 / sigma_i
    """
    variances = true_probs * (1 - true_probs) / prices**2
    std_devs = np.sqrt(variances)

    inverse_vol = 1.0 / std_devs
    weights = inverse_vol / np.sum(inverse_vol)

    # Verify risk contributions
    risk_contributions = weights * std_devs
    total_risk = np.sqrt(np.sum((weights * std_devs) ** 2))  # uncorrelated

    return {
        "weights": weights.tolist(),
        "risk_contributions": risk_contributions.tolist(),
        "risk_contributions_normalized": (risk_contributions / np.sum(risk_contributions)).tolist(),
        "total_portfolio_risk": total_risk,
        "max_weight": float(np.max(weights)),
        "min_weight": float(np.min(weights)),
    }


def diversification_benefit(
    n_positions: list = None,
    sigma: float = 0.30,
    avg_correlation: float = 0.0,
) -> dict:
    """
    Compute diversification benefit as a function of number of positions.

    Portfolio std for N equal-weight uncorrelated assets:
        sigma_p = sigma * sqrt((1-rho)/N + rho)
    """
    if n_positions is None:
        n_positions = [1, 2, 5, 10, 20, 50, 100]

    results = []
    for N in n_positions:
        port_var = sigma**2 * ((1 - avg_correlation) / N + avg_correlation)
        port_std = np.sqrt(port_var)
        risk_reduction = 1 - port_std / sigma

        results.append({
            "N": N,
            "portfolio_std": port_std,
            "risk_reduction_pct": risk_reduction * 100,
        })

    # Asymptotic floor
    asymptotic_std = sigma * np.sqrt(avg_correlation) if avg_correlation > 0 else 0

    return {
        "results": results,
        "asymptotic_std": asymptotic_std,
        "single_asset_std": sigma,
    }


# =============================================================================
# 8. COMPOUND GROWTH AND REBALANCING
# =============================================================================
"""
GEOMETRIC MEAN MAXIMIZATION:

The key insight: for multiplicative processes, the long-run growth rate is
determined by the GEOMETRIC mean, not the arithmetic mean.

    Arithmetic mean: A = (1/N) * Sum(r_i)
    Geometric mean:  G = (Product(1 + r_i))^(1/N) - 1

    Relationship:
        G approx A - sigma^2 / 2

    The "volatility drag" sigma^2/2 is why high-variance strategies
    underperform in the long run even with good average returns.

WHY REBALANCING HELPS:

    Consider two assets with i.i.d. returns, each with:
        Arithmetic mean: mu
        Variance: sigma^2

    Buy-and-hold a 50/50 portfolio:
        After T periods: wealth = 0.5 * W1(T) + 0.5 * W2(T)
        Each W_i(T) has geometric growth rate: mu - sigma^2/2

    Rebalanced 50/50 portfolio:
        Portfolio return each period: r_p = 0.5*r_1 + 0.5*r_2
        Variance of r_p: sigma_p^2 = sigma^2/2  (if uncorrelated)
        Geometric growth rate: mu - sigma_p^2/2 = mu - sigma^2/4

    Rebalancing bonus: sigma^2/4  (per period)

    This is because rebalancing REDUCES VARIANCE without changing the
    arithmetic mean, and lower variance means less volatility drag.

KELLY IS A SPECIAL CASE:

    Kelly criterion maximizes E[ln(W)] = geometric growth rate.

    For a single binary bet with probability p and odds b:
        f* = p - (1-p)/b = (p*b - (1-p)) / b

    For a portfolio of N independent binary bets:
        f_i* = p_i - (1-p_i) / b_i  (each sized independently)

    Kelly is the special case of log-optimal portfolio theory where
    the investment universe consists of binary bets.

LOG-OPTIMAL PORTFOLIO THEORY:

    The log-optimal portfolio maximizes:
        max_w  E[ln(1 + w'*r)]

    First-order condition:
        E[r_i / (1 + w'*r)] = 0  for all i

    Properties:
    1. Maximizes geometric growth rate
    2. Dominates any other strategy in the long run (Breiman, 1961)
    3. Can have extreme short-term drawdowns
    4. Half-Kelly reduces variance by 75% while keeping 75% of growth

REBALANCING PREMIUM FORMULA (Fernholz & Shay):

    For a portfolio of N stocks with weights w_i:

    gamma = (1/2) * Sum_i w_i * sigma_i^2 - (1/2) * sigma_portfolio^2

    This is ALWAYS non-negative (by convexity of variance).

    Conditions for large rebalancing premium:
    1. High individual asset volatility
    2. Low correlation between assets
    3. Many assets (diversification)
    4. Weights far from market-cap weights (equal weight is best)

    For equal weight, uncorrelated assets:
        gamma = (1/2) * sigma^2 * (1 - 1/N)
"""


def geometric_vs_arithmetic(
    mu: float = 0.10,
    sigma: float = 0.30,
    n_years: int = 20,
    n_sims: int = 10000,
) -> dict:
    """
    Demonstrate the difference between arithmetic and geometric mean returns.

    Key formula: G approx A - sigma^2/2
    """
    A = mu
    G_theoretical = mu - sigma**2 / 2
    drag = sigma**2 / 2

    # Simulation using log-normal returns to avoid negative wealth
    # If log-return ~ N(mu - sigma^2/2, sigma^2), then simple return is log-normal
    # with arithmetic mean mu.
    log_mu = mu - sigma**2 / 2  # drift in log space
    log_returns = np.random.normal(log_mu, sigma, (n_sims, n_years))
    final_wealth = np.exp(np.sum(log_returns, axis=1))

    realized_geometric = np.exp(np.mean(log_returns, axis=1)) - 1

    return {
        "arithmetic_mean": A,
        "theoretical_geometric_mean": G_theoretical,
        "volatility_drag": drag,
        "simulated_geometric_mean": float(np.mean(realized_geometric)),
        "median_final_wealth": float(np.median(final_wealth)),
        "mean_final_wealth": float(np.mean(final_wealth)),
        "prob_below_1": float(np.mean(final_wealth < 1.0)),
        "n_years": n_years,
    }


def rebalancing_premium_simulation(
    n_assets: int = 10,
    annual_vol: float = 0.30,
    correlation: float = 0.0,
    n_years: int = 10,
    n_sims: int = 5000,
) -> dict:
    """
    Simulate the rebalancing premium for a portfolio of assets.

    Compares:
    1. Buy-and-hold equal weight
    2. Daily rebalanced equal weight
    3. Theoretical Fernholz premium
    """
    daily_vol = annual_vol / np.sqrt(252)
    n_days = n_years * 252
    weights = np.ones(n_assets) / n_assets

    # Build correlation matrix
    corr_matrix = np.full((n_assets, n_assets), correlation)
    np.fill_diagonal(corr_matrix, 1.0)
    L = np.linalg.cholesky(corr_matrix)

    rebal_wealth_list = []
    bh_wealth_list = []

    for _ in range(n_sims):
        # Generate correlated returns
        z = np.random.randn(n_days, n_assets)
        correlated_z = z @ L.T
        daily_returns = correlated_z * daily_vol

        # Rebalanced portfolio
        rebal_wealth = 1.0
        for d in range(n_days):
            port_ret = np.dot(weights, daily_returns[d])
            rebal_wealth *= (1 + port_ret)

        # Buy-and-hold: each asset compounds independently, then average
        asset_final = np.prod(1 + daily_returns, axis=0)  # compound each asset
        bh_wealth = np.dot(weights, asset_final)

        rebal_wealth_list.append(rebal_wealth)
        bh_wealth_list.append(bh_wealth)

    rebal_arr = np.array(rebal_wealth_list)
    bh_arr = np.array(bh_wealth_list)

    rebal_cagr = rebal_arr ** (1 / n_years) - 1
    bh_cagr = bh_arr ** (1 / n_years) - 1

    # Theoretical Fernholz premium
    # gamma = (1/2) * sum(w_i * sigma_i^2) - (1/2) * sigma_portfolio^2
    # For equal weight, equal vol:
    #   sum(w_i * sigma_i^2) = sigma^2
    #   sigma_portfolio^2 = sigma^2 * ((1-rho)/N + rho)
    #   gamma = (1/2) * sigma^2 * (1 - (1-rho)/N - rho)
    #         = (1/2) * sigma^2 * (1-rho) * (1 - 1/N)
    theoretical_premium = 0.5 * annual_vol**2 * (1 - correlation) * (1 - 1 / n_assets)

    return {
        "n_assets": n_assets,
        "annual_vol": annual_vol,
        "correlation": correlation,
        "mean_rebal_cagr": float(np.mean(rebal_cagr)),
        "mean_bh_cagr": float(np.mean(bh_cagr)),
        "simulated_premium": float(np.mean(rebal_cagr) - np.mean(bh_cagr)),
        "theoretical_premium": theoretical_premium,
        "rebal_sharpe": float(np.mean(rebal_cagr) / np.std(rebal_cagr)) if np.std(rebal_cagr) > 0 else 0,
        "bh_sharpe": float(np.mean(bh_cagr) / np.std(bh_cagr)) if np.std(bh_cagr) > 0 else 0,
    }


# =============================================================================
# NUMERICAL EXAMPLES - Run all analyses
# =============================================================================

def run_all_examples():
    """Execute all numerical examples and print results."""
    print("=" * 80)
    print("ADVANCED MATHEMATICAL FRAMEWORKS - NUMERICAL EXAMPLES")
    print("=" * 80)

    # --- 1. Shannon's Demon ---
    print("\n" + "=" * 80)
    print("1. SHANNON'S DEMON / VOLATILITY HARVESTING")
    print("=" * 80)

    # Basic rebalancing bonus
    print("\n--- Rebalancing Bonus Formula ---")
    for w in [0.25, 0.50, 0.75]:
        for sigma in [0.10, 0.30, 0.50]:
            bonus = rebalancing_bonus(w, sigma, sigma, rho=0.0)
            print(f"  w={w:.2f}, sigma={sigma:.2f}: bonus = {bonus:.4f} ({bonus*100:.2f}%)")

    # Full simulation
    print("\n--- Simulation: 20 uncorrelated positions, rebalanced daily ---")
    sim_result = simulate_shannons_demon(
        n_assets=20, n_days=252, n_simulations=10000, daily_vol=0.03
    )
    for k, v in sim_result.items():
        if isinstance(v, float):
            print(f"  {k}: {v:.6f}")
        else:
            print(f"  {k}: {v}")

    # Optimal frequency
    print("\n--- Optimal Rebalancing Frequency ---")
    for tc in [0.005, 0.01, 0.02]:
        freq = optimal_rebalancing_frequency(sigma=0.03 * np.sqrt(252), transaction_cost=tc)
        print(f"\n  Transaction cost = {tc}:")
        for k, v in freq.items():
            print(f"    {k}: {v:.4f}")

    # --- 2. Grid Trading ---
    print("\n" + "=" * 80)
    print("2. GRID TRADING MATHEMATICS")
    print("=" * 80)

    grid = grid_trading_analysis()
    print("\n--- Grid Trading Analysis (default params) ---")
    for k, v in grid.items():
        print(f"  {k}: {v:.4f}" if isinstance(v, float) else f"  {k}: {v}")

    print("\n--- Grid Spacing Sensitivity ---")
    for spacing in [0.02, 0.03, 0.05, 0.08, 0.10]:
        g = grid_trading_analysis(grid_spacing=spacing)
        print(f"  spacing={spacing:.2f}: profit={g['total_expected_profit']:.4f}, "
              f"optimal_spacing={g['optimal_grid_spacing']:.4f}")

    print("\n--- Grid vs Market Making ---")
    gvm = grid_vs_market_making()
    for regime, data in gvm.items():
        print(f"\n  {regime.upper()} market:")
        for k, v in data.items():
            print(f"    {k}: {v:.4f}")

    # --- 3. Pairs Trading ---
    print("\n" + "=" * 80)
    print("3. PAIRS TRADING FRAMEWORK")
    print("=" * 80)

    # Generate a mean-reverting spread
    print("\n--- OU Parameter Estimation (synthetic data) ---")
    true_theta, true_mu, true_sigma = 0.1, 0.0, 0.02
    n = 500
    spread = np.zeros(n)
    for t in range(1, n):
        spread[t] = spread[t-1] + true_theta * (true_mu - spread[t-1]) + true_sigma * np.random.randn()
    ou_params = estimate_ou_parameters(spread)
    print(f"  True:      theta={true_theta}, mu={true_mu}, sigma={true_sigma}")
    for k, v in ou_params.items():
        if isinstance(v, float):
            print(f"  Estimated: {k} = {v:.4f}")
        else:
            print(f"  Estimated: {k} = {v}")

    # Trading simulation
    print("\n--- Pairs Trading Simulation ---")
    pairs = pairs_trading_simulation()
    for k, v in pairs.items():
        print(f"  {k}: {v:.4f}" if isinstance(v, float) else f"  {k}: {v}")

    # Logit transform
    print("\n--- Logit Transform Analysis ---")
    logit = logit_transform_analysis()
    for k, v in logit.items():
        print(f"  {k}: {v}")

    # --- 4. Calendar Spreads ---
    print("\n" + "=" * 80)
    print("4. CALENDAR SPREAD PRICING")
    print("=" * 80)

    print("\n--- Calendar Spread Model ---")
    for p_daily in [0.001, 0.005, 0.01]:
        cs = calendar_spread_model(p_daily, T1=30, T2=90)
        print(f"\n  p_daily = {p_daily}:")
        for k, v in cs.items():
            print(f"    {k}: {v:.6f}")

    print("\n--- Term Structure Mispricing Detection ---")
    # Simulate a mispriced market
    market = {30: 0.10, 60: 0.18, 90: 0.30, 180: 0.45}
    mispricing = detect_term_structure_mispricing(market)
    print(f"  Market prices: {market}")
    print(f"  Implied dailies: {mispricing['implied_dailies']}")
    if mispricing['mispricings']:
        for mp in mispricing['mispricings']:
            print(f"  Mispricing: T1={mp['T1']}, T2={mp['T2']}, "
                  f"discrepancy={mp['discrepancy_pct']:.1f}%")

    # --- 5. Negative Risk ---
    print("\n" + "=" * 80)
    print("5. NEGATIVE RISK MATHEMATICS")
    print("=" * 80)

    print("\n--- Negative Risk Analysis ---")
    # Example: 4-outcome market with mispriced asks
    asks_arb = [0.22, 0.25, 0.20, 0.28]  # sum = 0.95 < 1.00
    nr = negative_risk_analysis(asks_arb)
    print(f"  Ask prices: {asks_arb}")
    for k, v in nr.items():
        if isinstance(v, float):
            print(f"  {k}: {v:.4f}")
        else:
            print(f"  {k}: {v}")

    asks_no_arb = [0.26, 0.25, 0.24, 0.28]  # sum = 1.03 > 1.00
    nr2 = negative_risk_analysis(asks_no_arb)
    print(f"\n  Ask prices: {asks_no_arb}")
    for k, v in nr2.items():
        if isinstance(v, float):
            print(f"  {k}: {v:.4f}")
        else:
            print(f"  {k}: {v}")

    print("\n--- Expected Frequency of Negative Risk ---")
    for K in [2, 4, 6, 10, 20]:
        freq = expected_negative_risk_frequency(K)
        print(f"  K={K:2d}: P(neg_risk)={freq['p_negative_risk_simulated']:.4f}, "
              f"wait ~{freq['expected_wait_markets']:.0f} market checks")

    # --- 6. Mean Reversion on Bounded Processes ---
    print("\n" + "=" * 80)
    print("6. MEAN REVERSION ON BOUNDED [0,1] PROCESSES")
    print("=" * 80)

    # Generate bounded price series
    print("\n--- Logit-OU Parameter Estimation ---")
    n = 300
    true_theta_l, true_mu_l, true_sigma_l = 0.05, 0.0, 0.2
    x_logit = np.zeros(n)
    for t in range(1, n):
        x_logit[t] = x_logit[t-1] + true_theta_l * (true_mu_l - x_logit[t-1]) + true_sigma_l * np.random.randn()
    prices_sim = 1 / (1 + np.exp(-x_logit))

    est = logit_ou_estimation(prices_sim)
    print(f"  True: theta={true_theta_l}, mu_logit={true_mu_l}, sigma_logit={true_sigma_l}")
    for k, v in est.items():
        if isinstance(v, float):
            print(f"  Est:  {k} = {v:.4f}")
        else:
            print(f"  Est:  {k} = {v}")

    print("\n--- Logit Bollinger Bands ---")
    for k_val in [1.5, 2.0, 2.5]:
        bb = logit_bollinger_bands(prices_sim, k=k_val)
        print(f"  k={k_val}: signal_rate={bb['signal_rate']:.4f}, "
              f"bands_valid={bb['bands_always_valid']}")

    # --- 7. Portfolio Construction ---
    print("\n" + "=" * 80)
    print("7. PORTFOLIO CONSTRUCTION")
    print("=" * 80)

    print("\n--- Risk Parity Allocation ---")
    prices_port = np.array([0.30, 0.50, 0.70, 0.85, 0.15])
    probs_port = np.array([0.35, 0.52, 0.68, 0.82, 0.20])
    rp = risk_parity_allocation(prices_port, probs_port)
    print(f"  Prices: {prices_port.tolist()}")
    print(f"  Probs:  {probs_port.tolist()}")
    print(f"  Weights: {[f'{w:.3f}' for w in rp['weights']]}")
    print(f"  Risk contributions: {[f'{r:.4f}' for r in rp['risk_contributions_normalized']]}")

    print("\n--- Diversification Benefit ---")
    for rho in [0.0, 0.1, 0.3]:
        div = diversification_benefit(avg_correlation=rho)
        print(f"\n  Correlation = {rho}:")
        for item in div["results"]:
            print(f"    N={item['N']:3d}: std={item['portfolio_std']:.4f}, "
                  f"risk_reduction={item['risk_reduction_pct']:.1f}%")
        print(f"    Asymptotic std: {div['asymptotic_std']:.4f}")

    print("\n--- Efficient Frontier (5 assets) ---")
    corr = np.eye(5)
    corr[0, 1] = corr[1, 0] = 0.3
    corr[2, 3] = corr[3, 2] = -0.2
    ef = prediction_market_efficient_frontier(prices_port, probs_port, corr)
    print(f"  Individual returns: {[f'{r:.3f}' for r in ef['individual_returns']]}")
    print(f"  Individual risks:   {[f'{r:.3f}' for r in ef['individual_risks']]}")
    print(f"  Frontier points: {ef['n_frontier_points']}")
    if ef['max_sharpe_idx'] is not None:
        idx = ef['max_sharpe_idx']
        print(f"  Max Sharpe: return={ef['frontier_returns'][idx]:.4f}, "
              f"risk={ef['frontier_risks'][idx]:.4f}")

    # --- 8. Compound Growth ---
    print("\n" + "=" * 80)
    print("8. COMPOUND GROWTH AND REBALANCING")
    print("=" * 80)

    print("\n--- Geometric vs Arithmetic Mean ---")
    ga = geometric_vs_arithmetic()
    for k, v in ga.items():
        if isinstance(v, float):
            print(f"  {k}: {v:.4f}")
        else:
            print(f"  {k}: {v}")

    print("\n--- Rebalancing Premium ---")
    for n_a in [5, 10, 20]:
        for rho in [0.0, 0.2]:
            rp_sim = rebalancing_premium_simulation(
                n_assets=n_a, correlation=rho, n_sims=3000
            )
            print(f"\n  N={n_a}, rho={rho}:")
            print(f"    Simulated premium:   {rp_sim['simulated_premium']:.4f} "
                  f"({rp_sim['simulated_premium']*100:.2f}%)")
            print(f"    Theoretical premium: {rp_sim['theoretical_premium']:.4f} "
                  f"({rp_sim['theoretical_premium']*100:.2f}%)")
            print(f"    Rebal Sharpe: {rp_sim['rebal_sharpe']:.3f}, "
                  f"B&H Sharpe: {rp_sim['bh_sharpe']:.3f}")

    print("\n" + "=" * 80)
    print("ALL EXAMPLES COMPLETE")
    print("=" * 80)


if __name__ == "__main__":
    run_all_examples()
