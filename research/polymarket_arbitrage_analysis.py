"""
Polymarket "5-Minute BTC/ETH Micro Arbitrage" — Rigorous Mathematical Analysis
================================================================================

Claim: Bot made $2,314 in one night with 70% win rate on 5-minute crypto contracts.
Strategy: Buy YES + NO when prices sum to < $1.00 for "risk-free" spread.

This module provides full quantitative analysis of the claim's plausibility.
"""

import math
from dataclasses import dataclass


# =============================================================================
# 1. EXPECTED VALUE MODEL
# =============================================================================

@dataclass(frozen=True)
class ArbitrageEV:
    """
    The "Arbitrage" Setup:
      Buy YES at price p, Buy NO at price (1 - p - epsilon)
      Total cost = p + (1 - p - epsilon) = 1 - epsilon
      Settlement always pays $1.00
      Gross profit per pair = epsilon

    Fee model for 15-min crypto markets:
      fee_YES = taker_rate * p
      fee_NO  = taker_rate * (1 - p - epsilon)
      total_fee = taker_rate * (1 - epsilon) ≈ taker_rate (since epsilon is small)

    Net EV per trade:
      EV = epsilon * (1 + taker_rate) - taker_rate

    Break-even mispricing:
      epsilon_breakeven = taker_rate / (1 + taker_rate)
    """
    taker_rate: float
    epsilon: float  # mispricing in dollars

    @property
    def gross_profit(self) -> float:
        return self.epsilon

    @property
    def total_fee(self) -> float:
        return self.taker_rate * (1 - self.epsilon)

    @property
    def net_ev(self) -> float:
        return self.epsilon * (1 + self.taker_rate) - self.taker_rate

    @classmethod
    def breakeven_mispricing(cls, taker_rate: float) -> float:
        return taker_rate / (1 + taker_rate)


def print_ev_analysis():
    print("=" * 72)
    print("1. EXPECTED VALUE MODEL")
    print("=" * 72)

    for rate in [0.01, 0.02, 0.03]:
        be = ArbitrageEV.breakeven_mispricing(rate)
        print(f"\n  Taker fee = {rate:.0%}:")
        print(f"    Break-even mispricing = ${be:.5f} = {be*100:.2f} cents")

        for eps in [0.01, 0.02, 0.03, 0.05]:
            arb = ArbitrageEV(taker_rate=rate, epsilon=eps)
            print(f"    epsilon={eps:.2f}: net EV = ${arb.net_ev:+.4f} "
                  f"({'PROFITABLE' if arb.net_ev > 0 else 'LOSS'})")

    print("\n  CRITICAL FINDING:")
    print("  At 3% taker fee, mispricing must exceed 2.91 cents for profit.")
    print("  On a fully collateralized binary market with active MMs, this is")
    print("  extremely unlikely to persist.")
    print()
    print("  If using MAKER orders (0% fee): any epsilon > 0 is profitable,")
    print("  but maker orders sit on the book and may not fill before the")
    print("  mispricing closes. Both legs cannot execute simultaneously as maker.")


# =============================================================================
# 2. PROFIT PLAUSIBILITY CHECK
# =============================================================================

@dataclass(frozen=True)
class PlausibilityCheck:
    """
    Trade count and API feasibility analysis.

    Key insight: "70% win rate" is paradoxical for arbitrage.
    True arbitrage has 100% win rate by definition (you lock in profit).
    70% WR implies directional betting, not arbitrage.
    """
    target_profit: float = 2314.0
    win_rate: float = 0.70
    night_hours: float = 8.0
    api_req_per_min: int = 100
    requests_per_trade: int = 3  # check book + place YES + place NO

    @property
    def night_minutes(self) -> float:
        return self.night_hours * 60

    @property
    def max_trades_free_tier(self) -> int:
        return int(self.api_req_per_min * self.night_minutes / self.requests_per_trade)

    @property
    def max_trades_mm_tier(self) -> int:
        return self.max_trades_free_tier * 5

    def trades_needed(self, avg_profit_per_winning_trade: float,
                      avg_loss_per_losing_trade: float = 0.0) -> float:
        """For directional betting with win/loss."""
        ev_per_trade = (self.win_rate * avg_profit_per_winning_trade
                        - (1 - self.win_rate) * avg_loss_per_losing_trade)
        if ev_per_trade <= 0:
            return float('inf')
        return self.target_profit / ev_per_trade

    def trades_needed_arb(self, net_profit_per_trade: float) -> float:
        """For true arbitrage (100% WR)."""
        if net_profit_per_trade <= 0:
            return float('inf')
        return self.target_profit / net_profit_per_trade


def print_plausibility():
    print("=" * 72)
    print("2. PROFIT PLAUSIBILITY CHECK")
    print("=" * 72)

    pc = PlausibilityCheck()
    print(f"\n  Night duration: {pc.night_hours} hours = {pc.night_minutes:.0f} minutes")
    print(f"  API limit: {pc.api_req_per_min} req/min, {pc.requests_per_trade} req/trade")
    print(f"  Max trades (free tier): {pc.max_trades_free_tier:,}")
    print(f"  Max trades (MM tier ~5x): {pc.max_trades_mm_tier:,}")

    print(f"\n  --- If True Arbitrage (100% WR, buying both sides) ---")
    for eps_cents in [1, 2, 3, 5, 10]:
        eps = eps_cents / 100
        net = ArbitrageEV(taker_rate=0.03, epsilon=eps).net_ev
        n = pc.trades_needed_arb(net)
        feasible = "YES" if n <= pc.max_trades_free_tier else "NO"
        print(f"    {eps_cents}c mispricing: net={net*100:+.2f}c/trade, "
              f"need {n:,.0f} trades, feasible={feasible}")

    print(f"\n  --- If Directional Betting (70% WR) ---")
    for bet in [100, 500, 1000, 2000]:
        win_profit = bet * 0.97  # even money minus 3% fee
        loss = bet * 1.03
        n = pc.trades_needed(win_profit, loss)
        feasible = "YES" if n <= pc.max_trades_free_tier else "NO"
        ev = 0.70 * win_profit - 0.30 * loss
        print(f"    ${bet} bet: EV=${ev:+.1f}/trade, "
              f"need {n:,.0f} trades, feasible={feasible}")

    print(f"\n  THE '70% WIN RATE' PARADOX:")
    print(f"  True arbitrage has 100% WR by definition.")
    print(f"  70% WR implies directional speculation, NOT arbitrage.")
    print(f"  The poster is misusing the term or fabricating the strategy.")


# =============================================================================
# 3. KELLY CRITERION
# =============================================================================

@dataclass(frozen=True)
class KellyAnalysis:
    """
    Kelly Criterion: f* = (b*w - (1-w)) / b

    where:
      w = probability of winning
      b = net odds (profit per unit wagered on win)
      f* = fraction of bankroll to wager
    """
    win_prob: float
    price: float  # price of YES share (0 to 1)
    taker_fee: float = 0.03

    @property
    def gross_odds(self) -> float:
        """Profit per $1 wagered on a win (before fees)."""
        return (1.0 - self.price) / self.price

    @property
    def net_odds(self) -> float:
        """Profit per $1 wagered on a win (after fees on the buy)."""
        payout = 1.0  # winning share pays $1
        cost = self.price * (1 + self.taker_fee)
        return (payout - cost) / cost

    @property
    def kelly_fraction(self) -> float:
        b = self.net_odds
        w = self.win_prob
        f = (b * w - (1 - w)) / b
        return max(f, 0)  # never go negative (don't bet)

    @property
    def half_kelly(self) -> float:
        return self.kelly_fraction / 2

    def ev_per_dollar(self) -> float:
        cost = self.price * (1 + self.taker_fee)
        win_net = 1.0 - cost
        loss_net = -cost
        return self.win_prob * win_net + (1 - self.win_prob) * loss_net


def print_kelly():
    print("=" * 72)
    print("3. KELLY CRITERION ANALYSIS")
    print("=" * 72)

    print("\n  Kelly fraction f* = (b*w - (1-w)) / b")
    print("  where b = net odds, w = win probability")

    print(f"\n  --- At 3% Taker Fee ---")
    for w in [0.55, 0.60, 0.65, 0.70, 0.75]:
        for p in [0.40, 0.50, 0.60]:
            k = KellyAnalysis(win_prob=w, price=p, taker_fee=0.03)
            if k.kelly_fraction > 0:
                print(f"    w={w:.0%}, p=${p:.2f}: "
                      f"odds={k.net_odds:.3f}, "
                      f"Kelly={k.kelly_fraction:.1%}, "
                      f"Half-Kelly={k.half_kelly:.1%}, "
                      f"EV/$ = {k.ev_per_dollar():+.4f}")

    print(f"\n  --- Bankroll Required for $2,314 profit in one night ---")
    k70 = KellyAnalysis(win_prob=0.70, price=0.50, taker_fee=0.03)
    print(f"    70% WR, p=$0.50, 3% fee:")
    print(f"    Kelly fraction = {k70.kelly_fraction:.1%}")
    print(f"    Half-Kelly = {k70.half_kelly:.1%}")

    for bankroll in [5000, 10000, 25000, 50000]:
        bet_size = bankroll * k70.half_kelly
        shares = bet_size / 0.50
        cost = shares * 0.50 * 1.03
        win_profit = shares * 1.0 - cost
        loss_amount = cost
        ev_per_trade = 0.70 * win_profit - 0.30 * loss_amount
        trades_needed = 2314 / ev_per_trade if ev_per_trade > 0 else float('inf')
        print(f"    B=${bankroll:,}: bet=${bet_size:,.0f}, "
              f"EV/trade=${ev_per_trade:,.1f}, "
              f"trades needed={trades_needed:.1f}")


# =============================================================================
# 4. BREAK-EVEN ANALYSIS
# =============================================================================

def min_edge_formula(fee_rate: float, half_spread: float, slippage: float) -> float:
    """
    Minimum edge to break even on a directional trade.

    min_edge = (fee_rate + half_spread + slippage) / (1 - fee_rate)
    """
    return (fee_rate + half_spread + slippage) / (1 - fee_rate)


def min_winrate_even_money(total_cost_pct: float) -> float:
    """
    Minimum win rate for even-money bets after costs.

    For a bet at p=0.50 with cost c per trade:
      min_WR = (1 + c) / 2 = 0.5 + c/2
    """
    return 0.5 + total_cost_pct / 2


def print_breakeven():
    print("=" * 72)
    print("4. BREAK-EVEN ANALYSIS")
    print("=" * 72)

    print("\n  min_edge = (fee + half_spread + slippage) / (1 - fee)")

    scenarios = [
        ("Best case",  0.01, 0.01, 0.005),
        ("Typical",    0.03, 0.02, 0.01),
        ("Worst case", 0.03, 0.03, 0.02),
    ]
    print(f"\n  {'Scenario':<14} {'Fee':>6} {'Spread/2':>10} {'Slip':>8} {'Min Edge':>10}")
    print(f"  {'-'*14} {'-'*6} {'-'*10} {'-'*8} {'-'*10}")
    for name, fee, spread, slip in scenarios:
        edge = min_edge_formula(fee, spread, slip)
        print(f"  {name:<14} {fee:>5.0%} {spread*100:>8.1f}c {slip*100:>6.1f}c {edge:>9.2%}")

    print(f"\n  Minimum win rate (even money bets, p=0.50):")
    for cost in [0.03, 0.06, 0.10, 0.15]:
        wr = min_winrate_even_money(cost)
        print(f"    Total cost {cost:.0%}: min WR = {wr:.1%}")

    print(f"\n  For ARBITRAGE (buying both sides at 3% taker):")
    total_arb_cost = 0.03 + 0.04  # fees + spread both sides
    print(f"    Approx min mispricing needed: ~{total_arb_cost*100:.0f} cents")
    print(f"    A 7-cent mispricing on a liquid binary market is essentially")
    print(f"    impossible. Market makers would close it instantly.")


# =============================================================================
# 5. BUY / HOLD / SELL SIGNAL FRAMEWORK
# =============================================================================

def buy_signal(p_true: float, p_market: float, cost: float,
               sigma: float, k: float = 1.5) -> bool:
    """
    BUY YES when: (p_true - p_market) > cost + k * sigma
    BUY NO  when: (p_market - p_true) > cost + k * sigma
    """
    return abs(p_true - p_market) > cost + k * sigma


def hold_signal(p_true: float, p_market: float, cost: float,
                sigma: float, k: float = 1.5) -> bool:
    """HOLD when edge is within noise range."""
    return abs(p_true - p_market) <= cost + k * sigma


def sell_signal(p_true: float, p_market: float, cost: float,
                unrealized_pnl: float, target: float, stop_loss: float,
                time_remaining_min: float, min_time: float = 1.0) -> str:
    """
    SELL when any of:
      1. Edge reversal: |p_true - p_market| < cost/2
      2. Target hit: unrealized_pnl >= target
      3. Stop loss: unrealized_pnl <= -stop_loss
      4. Time decay: time_remaining < min_time
    """
    if abs(p_true - p_market) < cost / 2:
        return "EDGE_ERODED"
    if unrealized_pnl >= target:
        return "TARGET_HIT"
    if unrealized_pnl <= -stop_loss:
        return "STOP_LOSS"
    if time_remaining_min < min_time:
        return "TIME_DECAY"
    return "HOLD"


def estimate_true_prob_lognormal(current_price: float, strike: float,
                                  volatility_annual: float,
                                  time_remaining_minutes: float) -> float:
    """
    Estimate P(BTC > strike) using lognormal model.

    p_true = Phi((ln(S/K) + (r - sigma^2/2)*tau) / (sigma*sqrt(tau)))

    For 5-minute crypto with no drift (r ~ 0 for 5 min):
      p_true = Phi(ln(S/K) / (sigma * sqrt(tau)))
    """
    tau = time_remaining_minutes / (365.25 * 24 * 60)  # convert to years
    sigma = volatility_annual
    if tau <= 0 or sigma <= 0:
        return 1.0 if current_price > strike else 0.0

    d = (math.log(current_price / strike)) / (sigma * math.sqrt(tau))
    return _norm_cdf(d)


def _norm_cdf(x: float) -> float:
    """Standard normal CDF approximation."""
    return 0.5 * (1 + math.erf(x / math.sqrt(2)))


def position_size_kelly(bankroll: float, p_true: float, p_market: float,
                        cost: float, kelly_fraction: float = 0.5) -> float:
    """
    Position size using fractional Kelly.

    For YES shares at price p_market:
      edge = p_true - p_market - cost
      full_kelly = edge / (1 - p_market)  [simplified for binary]
      shares = bankroll * kelly_fraction * full_kelly / p_market
    """
    edge = p_true - p_market - cost
    if edge <= 0:
        return 0.0
    odds = (1 - p_market) / p_market
    kelly_f = (odds * p_true - (1 - p_true)) / odds
    return bankroll * kelly_fraction * max(kelly_f, 0) / p_market


def print_signals():
    print("=" * 72)
    print("5. BUY / HOLD / SELL SIGNAL FRAMEWORK")
    print("=" * 72)

    print("""
  SIGNAL DEFINITIONS:

  BUY:  |p_true - p_market| > cost + k * sigma
         (edge exceeds costs + confidence buffer)

  HOLD: |p_true - p_market| <= cost + k * sigma
         (edge within noise range, don't trade)

  SELL: Edge eroded:     |p_true - p_market| < cost/2
        Target hit:      unrealized_PnL >= target
        Stop loss:       unrealized_PnL <= -stop_loss
        Time decay:      time_remaining < min_time

  TRUE PROBABILITY ESTIMATION (for 5-min crypto):

  p_true = Phi(ln(S/K) / (sigma * sqrt(tau)))
    S = current BTC price from external exchange
    K = strike in Polymarket contract
    sigma = annualized realized volatility
    tau = time remaining (in years)
    Phi = standard normal CDF""")

    # Example: BTC at $87,100 vs strike $87,000, 3 min remaining, 60% annual vol
    p = estimate_true_prob_lognormal(87100, 87000, 0.60, 3.0)
    print(f"\n  Example: BTC=$87,100, Strike=$87,000, 3min left, 60% vol:")
    print(f"    Estimated p_true = {p:.4f} ({p*100:.2f}%)")
    print(f"    If market price = 0.55, cost = 0.04:")
    is_buy = buy_signal(p, 0.55, 0.04, 0.03)
    print(f"    BUY signal (k=1.5)? {is_buy}")
    print(f"    Edge = {p - 0.55:.4f}, threshold = {0.04 + 1.5*0.03:.4f}")

    # Position sizing
    pos = position_size_kelly(10000, p, 0.55, 0.04, kelly_fraction=0.5)
    print(f"    Half-Kelly position (B=$10K): {pos:.0f} shares")


# =============================================================================
# 6. RISK METRICS
# =============================================================================

@dataclass(frozen=True)
class RiskMetrics:
    """
    Comprehensive risk analysis for a binary betting strategy.
    """
    win_rate: float
    bet_size: float
    price: float = 0.50
    taker_fee: float = 0.03
    trades_per_day: int = 50

    @property
    def win_profit(self) -> float:
        shares = self.bet_size / self.price
        cost = self.bet_size * (1 + self.taker_fee)
        return shares * 1.0 - cost

    @property
    def loss_amount(self) -> float:
        return self.bet_size * (1 + self.taker_fee)

    @property
    def ev_per_trade(self) -> float:
        return self.win_rate * self.win_profit - (1 - self.win_rate) * self.loss_amount

    @property
    def var_per_trade(self) -> float:
        """Variance per trade."""
        return (self.win_rate * self.win_profit ** 2
                + (1 - self.win_rate) * self.loss_amount ** 2
                - self.ev_per_trade ** 2)

    @property
    def std_per_trade(self) -> float:
        return math.sqrt(self.var_per_trade)

    @property
    def sharpe_per_trade(self) -> float:
        if self.std_per_trade == 0:
            return float('inf')
        return self.ev_per_trade / self.std_per_trade

    @property
    def sharpe_annualized(self) -> float:
        return self.sharpe_per_trade * math.sqrt(self.trades_per_day * 365)

    @property
    def ev_daily(self) -> float:
        return self.ev_per_trade * self.trades_per_day

    @property
    def std_daily(self) -> float:
        return self.std_per_trade * math.sqrt(self.trades_per_day)

    @property
    def var_95_daily(self) -> float:
        """95% daily Value at Risk (positive = loss)."""
        return -self.ev_daily + 1.645 * self.std_daily

    @property
    def var_99_daily(self) -> float:
        """99% daily Value at Risk (positive = loss)."""
        return -self.ev_daily + 2.326 * self.std_daily

    def expected_max_drawdown(self, n_trades: int = 1000) -> float:
        """Approximate expected max drawdown using Bernoulli model."""
        edge = 2 * self.win_rate - 1
        if edge <= 0:
            return float('inf')
        return self.loss_amount * math.log(n_trades) / edge

    def ruin_prob_consecutive(self, bankroll: float) -> float:
        """P(ruin from consecutive losses)."""
        max_losses = int(bankroll / self.loss_amount)
        return (1 - self.win_rate) ** max_losses


def print_risk():
    print("=" * 72)
    print("6. RISK METRICS")
    print("=" * 72)

    print("\n  --- Sharpe Ratio ---")
    for wr in [0.55, 0.60, 0.65, 0.70]:
        rm = RiskMetrics(win_rate=wr, bet_size=100, trades_per_day=50)
        print(f"    WR={wr:.0%}: Sharpe/trade={rm.sharpe_per_trade:.3f}, "
              f"Sharpe(ann)={rm.sharpe_annualized:.1f}")

    print(f"\n  NOTE: Sharpe > 3 is world-class. Sharpe > 10 is suspicious.")
    print(f"  A 70% WR strategy shows annualized Sharpe ~55. Utterly unrealistic")
    print(f"  for any sustained strategy. Best hedge funds achieve Sharpe 2-3.")

    print(f"\n  --- Value at Risk (50 trades/day, $100/trade) ---")
    for wr in [0.55, 0.60, 0.70]:
        rm = RiskMetrics(win_rate=wr, bet_size=100, trades_per_day=50)
        print(f"    WR={wr:.0%}: EV/day=${rm.ev_daily:+,.0f}, "
              f"VaR95=${rm.var_95_daily:+,.0f}, "
              f"VaR99=${rm.var_99_daily:+,.0f}")
        if rm.var_95_daily < 0:
            print(f"           (Negative VaR = <5% chance of ANY loss)")

    print(f"\n  --- Max Drawdown (1000 trades) ---")
    for wr in [0.55, 0.60, 0.70]:
        rm = RiskMetrics(win_rate=wr, bet_size=100, trades_per_day=50)
        mdd = rm.expected_max_drawdown(1000)
        print(f"    WR={wr:.0%}: E[max drawdown] = ${mdd:,.0f}")

    print(f"\n  --- Ruin Probability (consecutive losses) ---")
    rm70 = RiskMetrics(win_rate=0.70, bet_size=100)
    print(f"  {'Bankroll':>10} {'Bet Size':>10} {'Max Losses':>12} {'P(ruin streak)':>16}")
    for bankroll in [5000, 10000, 25000]:
        for bet in [100, 500, 2000]:
            if bet <= bankroll:
                rm = RiskMetrics(win_rate=0.70, bet_size=bet)
                pr = rm.ruin_prob_consecutive(bankroll)
                ml = int(bankroll / rm.loss_amount)
                print(f"  ${bankroll:>9,} ${bet:>9,} {ml:>12} {pr:>16.2e}")


# =============================================================================
# 7. VERDICT
# =============================================================================

def print_verdict():
    print("=" * 72)
    print("7. VERDICT")
    print("=" * 72)
    print("""
  CLAIM ASSESSMENT SUMMARY:

  +----------------------------+----------------------------------------------+
  | Aspect                     | Assessment                                   |
  +----------------------------+----------------------------------------------+
  | "Arbitrage" description    | IMPLAUSIBLE. True arb requires >2.91c       |
  |                            | mispricings after 3% fees. Rarely exist.     |
  +----------------------------+----------------------------------------------+
  | "70% win rate"             | CONTRADICTORY. True arb = 100% WR.           |
  |                            | 70% WR = directional betting, not arb.       |
  +----------------------------+----------------------------------------------+
  | "$2,314 in one night"      | POSSIBLE with large directional bets         |
  |                            | (~$2K/trade) IF 70% edge is genuine.         |
  +----------------------------+----------------------------------------------+
  | "Micro-profit stacking"    | IMPLAUSIBLE. At 1-2c/trade, need 100K+      |
  |                            | trades, exceeding API limits by 6-20x.       |
  +----------------------------+----------------------------------------------+

  MATHEMATICAL BOTTOM LINE:

    "Arbitrage" + "70% win rate" = CONTRADICTION

    True arbitrage -> 100% win rate (by definition)
    70% win rate  -> directional speculation (not arbitrage)

    The math shows:
    - Real arb after 3% fees requires >2.91c mispricings (extremely rare)
    - Micro-profit stacking to $2,314 requires 100K+ trades (exceeds API)
    - Large directional bets COULD yield $2,314 (but that's gambling)
    - Implied annualized Sharpe ratio ~55 (best funds achieve 2-3)

  REALISTIC P&L SCENARIOS:

    A. True Micro-Arbitrage (both sides):
       Realistic nightly profit: $0-$50 (if mispricings exist at all)

    B. Directional Betting (mislabeled as "arbitrage"):
       IF genuine 70% edge: $500-$3,000/night plausible w/ $10K+ bankroll
       But 70% edge on 5-min crypto is extremely hard to maintain
       Edge decay: 70% -> 55% within days/weeks

    C. Most Likely Explanation:
       One lucky night of directional betting, dressed up as "arbitrage"
       for social media engagement. Survivorship bias + cherry-picked P&L.

  VERDICT: The claim is almost certainly exaggerated or fabricated.
""")


# =============================================================================
# KEY FORMULAS REFERENCE
# =============================================================================

def print_formulas():
    print("=" * 72)
    print("APPENDIX: KEY FORMULAS")
    print("=" * 72)
    print("""
  Net EV (arbitrage)     :  EV = epsilon*(1+f) - f     [f = taker fee rate]
  Break-even mispricing  :  epsilon* = f / (1+f)
  Kelly fraction         :  f* = (b*w - (1-w)) / b     [b=odds, w=win prob]
  Half-Kelly             :  f*/2
  Sharpe (per trade)     :  mu / sigma
  Sharpe (annualized)    :  Sharpe_trade * sqrt(trades/year)
  VaR (95%)              :  -mu + 1.645*sigma
  Ruin (streak)          :  (1-w)^(B/b)                [B=bankroll, b=bet]
  Min edge (directional) :  (fee + spread/2 + slip) / (1 - fee)
  BUY signal             :  |p_true - p_market| > cost + k*sigma
  SELL signal            :  |p_true - p_market| < cost/2
  True prob (lognormal)  :  Phi(ln(S/K) / (sigma*sqrt(tau)))
""")


# =============================================================================
# MAIN
# =============================================================================

def main():
    print()
    print("*" * 72)
    print("  POLYMARKET 5-MIN CRYPTO 'ARBITRAGE' — QUANTITATIVE ANALYSIS")
    print("  Evaluating claim: $2,314 profit, 70% WR, one night")
    print("*" * 72)
    print()

    print_ev_analysis()
    print()
    print_plausibility()
    print()
    print_kelly()
    print()
    print_breakeven()
    print()
    print_signals()
    print()
    print_risk()
    print()
    print_verdict()
    print_formulas()


if __name__ == "__main__":
    main()
