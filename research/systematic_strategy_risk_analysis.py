"""
Systematic Strategy Risk Analysis for Prediction Market + Crypto Trading
=========================================================================

Quantitative risk framework covering rebalancing, grid trading, pairs trading,
negative risk / multi-outcome, calendar spreads, execution risk, and
portfolio-level circuit breakers.

Written for the polymarket-agents bot architecture.
Run this file to print the full risk analysis with quantified limits.
"""

import math
from dataclasses import dataclass
from typing import Tuple


# =============================================================================
# CONSTANTS — Polymarket Fee Structure (March 2026)
# =============================================================================

TAKER_FEE = 0.03        # 3% taker fee on Polymarket
MAKER_FEE = 0.00        # 0% maker fee (maker rebate = 0)
POLYGON_GAS = 0.005     # ~$0.005 per tx on Polygon (negligible)
TYPICAL_SPREAD = 0.02   # 2% typical bid-ask on mid-liquidity markets
SLIPPAGE_PER_100 = 0.01 # 1% additional slippage per $100 on thin markets


# =============================================================================
# 1. REBALANCING RISK ANALYSIS
# =============================================================================

@dataclass(frozen=True)
class RebalancingCosts:
    """
    Models the break-even analysis for portfolio rebalancing on Polymarket.

    The "rebalancing premium" (volatility harvesting) from a 2-asset portfolio is:
        rebal_premium ~ 0.5 * w1 * w2 * sigma1^2 * sigma2^2 * correlation_factor

    For binary contracts with bounded [0,1] prices, realized vol is typically
    30-80% annualized (much higher than equities).
    """
    portfolio_value: float
    num_positions: int
    rebalance_threshold_pct: float  # e.g. 0.05 = rebalance when 5% off target
    avg_position_volatility: float  # annualized vol of binary contract price
    fee_per_trade: float = TAKER_FEE
    spread_cost: float = TYPICAL_SPREAD / 2  # half-spread per side

    @property
    def cost_per_rebalance(self) -> float:
        """Total cost of one rebalancing event (both legs)."""
        avg_trade_size = self.portfolio_value * self.rebalance_threshold_pct
        fee_cost = avg_trade_size * self.fee_per_trade
        spread_cost = avg_trade_size * self.spread_cost
        return fee_cost + spread_cost

    @property
    def cost_per_rebalance_maker(self) -> float:
        """Cost if using limit orders (maker, 0% fee)."""
        avg_trade_size = self.portfolio_value * self.rebalance_threshold_pct
        return avg_trade_size * 0.002  # minimal spread cost with maker orders

    def rebalances_per_year(self, frequency_days: float) -> float:
        return 365.0 / frequency_days

    def annual_rebalancing_cost(self, frequency_days: float) -> float:
        return self.cost_per_rebalance * self.rebalances_per_year(frequency_days)

    def annual_rebalancing_cost_maker(self, frequency_days: float) -> float:
        return self.cost_per_rebalance_maker * self.rebalances_per_year(frequency_days)

    def volatility_harvesting_premium(self) -> float:
        """
        Approximate annual rebalancing premium for an equal-weight portfolio.

        For N uncorrelated assets with equal vol sigma:
            premium ~ 0.5 * (1 - 1/N) * sigma^2

        For binary contracts, sigma is typically 0.30-0.80 annualized.
        This is the theoretical UPPER BOUND -- real premium is lower due to:
        - Positive correlation between positions
        - Discrete rebalancing (not continuous)
        - Transaction costs eating into the premium
        """
        n = self.num_positions
        sigma = self.avg_position_volatility
        return 0.5 * (1 - 1 / n) * sigma ** 2

    def net_rebalancing_value(self, frequency_days: float) -> float:
        premium = self.volatility_harvesting_premium() * self.portfolio_value
        cost = self.annual_rebalancing_cost(frequency_days)
        return premium - cost

    def net_rebalancing_value_maker(self, frequency_days: float) -> float:
        premium = self.volatility_harvesting_premium() * self.portfolio_value
        cost = self.annual_rebalancing_cost_maker(frequency_days)
        return premium - cost


def print_rebalancing_risks():
    print("=" * 78)
    print("1. REBALANCING RISK ANALYSIS")
    print("=" * 78)

    print("""
  KEY RISKS:
  - Transaction costs can EXCEED rebalancing premium (especially at 3% taker)
  - Over-rebalancing in trending markets locks in losses (sell winners too early)
  - Under-rebalancing misses the volatility harvesting benefit
  - Each rebalance is a TAXABLE EVENT (short-term capital gains)
  - On Polymarket's CLOB, rebalancing patterns are visible to all participants
    """)

    print("  --- Cost vs. Premium Analysis (Portfolio = $1,000) ---\n")

    scenarios = [
        ("5 positions, low vol",  5, 0.30),
        ("5 positions, high vol", 5, 0.60),
        ("10 positions, low vol", 10, 0.30),
        ("10 positions, high vol", 10, 0.60),
    ]

    for label, n, vol in scenarios:
        rc = RebalancingCosts(
            portfolio_value=1000,
            num_positions=n,
            rebalance_threshold_pct=0.05,
            avg_position_volatility=vol,
        )
        premium = rc.volatility_harvesting_premium() * 100
        print(f"  {label}:")
        print(f"    Theoretical premium:   {premium:.1f}% annually")
        print(f"    Cost/rebalance (taker): ${rc.cost_per_rebalance:.2f}")
        print(f"    Cost/rebalance (maker): ${rc.cost_per_rebalance_maker:.2f}")

        for freq in [1, 7, 30]:
            net_taker = rc.net_rebalancing_value(freq)
            net_maker = rc.net_rebalancing_value_maker(freq)
            print(f"    Every {freq:>2}d: taker net=${net_taker:>+8.2f}/yr, "
                  f"maker net=${net_maker:>+8.2f}/yr")
        print()

    print("""  VERDICT ON REBALANCING:
  - With TAKER orders (3%): rebalancing is UNPROFITABLE for most portfolios.
    Only viable with >10 uncorrelated positions AND high volatility (>50% ann).
  - With MAKER orders (0%): profitable at weekly+ frequency for diverse portfolios.
  - OPTIMAL FREQUENCY: Weekly for maker orders, monthly for taker orders.
  - NEVER rebalance daily with taker fees -- you will lose money to costs.

  RECOMMENDED LIMITS:
  - Min rebalance threshold: 10% drift from target weight
  - Max rebalance frequency: 1x per week (maker) / 1x per month (taker)
  - Use LIMIT ORDERS ONLY for rebalancing (patience > urgency)
  - Tax budget: reserve 25-37% of rebalancing gains for short-term cap gains
    """)


# =============================================================================
# 2. GRID TRADING RISK ANALYSIS
# =============================================================================

@dataclass(frozen=True)
class GridTradeAnalysis:
    """
    Grid trading on binary contracts [0, 1].

    A grid places buy and sell orders at fixed intervals.
    For a binary contract, price is bounded [0, 1], so a grid from
    $0.30 to $0.70 with $0.05 spacing has 8 levels.

    The FUNDAMENTAL problem: grid trading profits from mean reversion
    but binary contracts resolve to 0 or 1, guaranteeing a one-directional
    move at resolution. Every sell order that fills on the way to 1.00
    is profit you gave away.
    """
    grid_low: float       # lowest grid price
    grid_high: float      # highest grid price
    grid_spacing: float   # distance between grid levels
    capital_per_level: float
    taker_fee: float = TAKER_FEE

    @property
    def num_levels(self) -> int:
        return int((self.grid_high - self.grid_low) / self.grid_spacing) + 1

    @property
    def total_capital_required(self) -> float:
        return self.num_levels * self.capital_per_level

    @property
    def capital_at_risk_in_grid(self) -> float:
        """Capital locked in unfilled orders earning nothing."""
        return self.total_capital_required * 0.5  # ~half typically unfilled

    def profit_per_round_trip(self) -> float:
        """Profit from one buy-then-sell cycle at adjacent grid levels."""
        gross = self.grid_spacing * (self.capital_per_level / self.grid_low)
        fees = 2 * self.capital_per_level * self.taker_fee  # buy + sell
        return gross - fees

    def profit_per_round_trip_maker(self) -> float:
        """Profit with maker orders (0% fee)."""
        return self.grid_spacing * (self.capital_per_level / self.grid_low)

    def max_loss_trending_up(self) -> float:
        """
        Worst case: contract goes from grid_low to 1.00.
        All sell orders fill, you sold every level and miss the upside.

        Loss = sum of (1.00 - sell_price) * shares_at_level
        This is opportunity cost, not realized loss (you still profit per trade),
        but your NET position is short and the contract resolves at $1.
        """
        total_opportunity_loss = 0.0
        price = self.grid_low + self.grid_spacing
        while price <= min(self.grid_high, 1.0):
            shares = self.capital_per_level / (price - self.grid_spacing)
            opportunity_loss = (1.0 - price) * shares
            total_opportunity_loss += opportunity_loss
            price += self.grid_spacing
        return total_opportunity_loss

    def max_loss_trending_down(self) -> float:
        """
        Worst case: contract goes from grid_high to 0.00.
        All buy orders fill, contract resolves at $0.
        Loss = sum of buy_price * shares at each level.
        """
        total_loss = 0.0
        price = self.grid_high - self.grid_spacing
        while price >= self.grid_low:
            shares = self.capital_per_level / price
            total_loss += price * shares
            price -= self.grid_spacing
        return total_loss

    def round_trips_to_break_even_vs_hold(self) -> float:
        """
        How many complete grid round-trips needed to compensate for
        missing a trending move to 1.00?
        """
        trending_loss = self.max_loss_trending_up()
        per_rt = self.profit_per_round_trip()
        if per_rt <= 0:
            return float('inf')
        return trending_loss / per_rt


def print_grid_risks():
    print("=" * 78)
    print("2. GRID TRADING RISK ANALYSIS")
    print("=" * 78)

    print("""
  KEY RISKS:
  - Binary contracts MUST resolve to 0 or 1 -- grid sells all upside
  - Grid trading in trending markets is SYSTEMATICALLY UNPROFITABLE
  - Capital locked in unfilled grid orders earns zero return
  - With 3% taker fees, grid spacing must exceed ~6% to profit per round-trip
  - Grid cannot adapt to new information (election results, news breaks)

  THE FUNDAMENTAL PROBLEM:
  Grid trading assumes mean reversion. Binary contracts are TERMINAL --
  they resolve to 0 or 1. A grid from $0.30 to $0.70 will sell every
  level as the contract moves to $0.95 on election night, capturing
  $0.05 per level but missing $0.25+ of upside per level.
    """)

    print("  --- Grid P&L Scenarios ---\n")

    configs = [
        ("Tight grid (5c spacing)", 0.30, 0.70, 0.05, 50),
        ("Wide grid (10c spacing)",  0.30, 0.70, 0.10, 50),
        ("Narrow range (5c)",        0.40, 0.60, 0.05, 50),
    ]

    for label, low, high, spacing, cap in configs:
        ga = GridTradeAnalysis(
            grid_low=low,
            grid_high=high,
            grid_spacing=spacing,
            capital_per_level=cap,
        )
        print(f"  {label} [{low:.2f} - {high:.2f}]:")
        print(f"    Levels: {ga.num_levels}, Capital required: ${ga.total_capital_required:.0f}")
        print(f"    Profit/round-trip (taker): ${ga.profit_per_round_trip():.2f}")
        print(f"    Profit/round-trip (maker): ${ga.profit_per_round_trip_maker():.2f}")
        print(f"    Max loss if trends to $1:  ${ga.max_loss_trending_up():.2f}")
        print(f"    Max loss if trends to $0:  ${ga.max_loss_trending_down():.2f}")
        print(f"    Round-trips to break even vs trending: "
              f"{ga.round_trips_to_break_even_vs_hold():.0f}")
        print()

    print("""  VERDICT ON GRID TRADING:
  - AVOID on binary contracts approaching resolution (within 2 weeks)
  - Only viable on long-dated contracts with genuine mean-reverting dynamics
  - Use MAKER orders only (taker fees destroy grid profitability)
  - Grid spacing must be >= 10 cents to survive fee drag
  - ALWAYS set a "grid kill" price: if contract crosses $0.80 or $0.20,
    CLOSE the grid and switch to directional or exit

  RECOMMENDED LIMITS:
  - Max capital in grid strategies: 15% of portfolio
  - Grid kill threshold: contract price > 0.80 or < 0.20 (close all orders)
  - Min grid spacing: max(0.10, 3 * total_fee_rate)
  - Max time in grid: exit 14 days before contract resolution
  - Loss limit per grid: 2% of total portfolio
    """)


# =============================================================================
# 3. PAIRS TRADING RISK ANALYSIS
# =============================================================================

@dataclass(frozen=True)
class PairsTradeRisk:
    """
    Pairs trading between two "correlated" prediction market contracts.

    Examples:
    - "Trump wins presidency" vs "Republicans win Senate"
    - "BTC > $100k Dec 31" vs "BTC > $90k Dec 31"
    - "Fed cuts in June" vs "Fed cuts in July"

    Key insight: prediction market "correlations" can PERMANENTLY decouple.
    Unlike equity pairs where mean reversion has economic justification,
    political/event outcomes are one-shot -- correlation is a bet on
    joint probability, not a statistical relationship.
    """
    contract_a_price: float  # current price of contract A
    contract_b_price: float  # current price of contract B
    expected_correlation: float  # historical/expected correlation
    position_size_per_leg: float

    @property
    def spread(self) -> float:
        return self.contract_a_price - self.contract_b_price

    @property
    def max_loss_per_side(self) -> float:
        """Max loss if one contract goes to 0 and you're long."""
        return self.position_size_per_leg

    @property
    def max_loss_total(self) -> float:
        """
        Worst case: long A (resolves NO = $0), short B (resolves YES = $1).
        Loss on A = position_size (lose entire long)
        Loss on B = (1 - entry_price) * shares_shorted
        """
        loss_a = self.position_size_per_leg
        shares_b = self.position_size_per_leg / self.contract_b_price
        loss_b = (1.0 - self.contract_b_price) * shares_b
        return loss_a + loss_b

    @property
    def max_loss_pct_of_capital(self) -> float:
        total_capital = 2 * self.position_size_per_leg
        return self.max_loss_total / total_capital

    def correlation_breakdown_loss(self, new_spread: float) -> float:
        """Loss if spread widens from expected to new_spread."""
        shares_a = self.position_size_per_leg / self.contract_a_price
        shares_b = self.position_size_per_leg / self.contract_b_price
        # Long A, short B: profit = A_move * shares_a - B_move * shares_b
        # If spread widens against us: A drops, B rises
        a_move = -(new_spread - self.spread) / 2
        b_move = (new_spread - self.spread) / 2
        return a_move * shares_a - b_move * shares_b

    def prob_of_decorrelation(self) -> float:
        """
        Rough estimate of P(permanent decorrelation).
        Based on the correlation: lower correlation = higher risk.
        For prediction markets, even "high correlation" pairs can decouple:
        - Ticket splitting (presidential vs congressional)
        - Conditional independence (Fed June vs Fed July)
        """
        # Heuristic: P(decorrelation) ~ (1 - correlation)^0.5
        return (1 - self.expected_correlation) ** 0.5


def print_pairs_risks():
    print("=" * 78)
    print("3. PAIRS TRADING RISK ANALYSIS")
    print("=" * 78)

    print("""
  KEY RISKS:
  - Correlation breakdown: "correlated" prediction markets can decouple PERMANENTLY
  - Unlike equities, there is no economic force pulling the spread back
  - Bounded [0,1] prices mean max loss is $1 per side, but that's 100% of position
  - Mean reversion assumption failure: spread can widen to $1.00
  - Entry/exit slippage doubled (two legs to manage)
  - Resolution risk: contracts may resolve at different times

  EXAMPLE DECORRELATIONS:
  - "Trump wins" vs "GOP wins Senate": ticket-splitting makes these semi-independent
  - "BTC > 100k" vs "BTC > 90k": if BTC is at $95k, these move in OPPOSITE directions
  - "Fed cuts June" vs "Fed cuts July": June cut makes July cut nearly certain,
    but June NO makes July uncertain -- asymmetric correlation
    """)

    print("  --- Pairs Trade Worst-Case Analysis ---\n")

    pairs = [
        ("Trump/GOP Senate", 0.55, 0.60, 0.75, 100),
        ("BTC >100k / >90k", 0.40, 0.65, 0.85, 100),
        ("Fed June / July",  0.30, 0.50, 0.70, 100),
    ]

    print(f"  {'Pair':<22} {'Spread':>7} {'MaxLoss':>8} {'MaxLoss%':>9} "
          f"{'P(decorr)':>10}")
    print(f"  {'-'*22} {'-'*7} {'-'*8} {'-'*9} {'-'*10}")

    for label, pa, pb, corr, size in pairs:
        pt = PairsTradeRisk(
            contract_a_price=pa,
            contract_b_price=pb,
            expected_correlation=corr,
            position_size_per_leg=size,
        )
        print(f"  {label:<22} {pt.spread:>+6.2f} "
              f"${pt.max_loss_total:>7.2f} "
              f"{pt.max_loss_pct_of_capital:>8.0%} "
              f"{pt.prob_of_decorrelation():>9.0%}")

    print("""
  CRITICAL INSIGHT:
  Even at 85% correlation, the probability of permanent decorrelation is ~39%.
  Unlike equity pairs, prediction market pairs have NO mean-reversion guarantee.
  The spread between "Trump wins" and "GOP wins Senate" could widen to $1.00
  if Trump wins but the Senate flips blue. This is not a tail event -- it's
  a plausible political outcome.

  VERDICT ON PAIRS TRADING:
  - Only viable for STRUCTURALLY linked contracts (same underlying event)
  - Example of valid pair: "BTC > 100k Dec 31" YES + "BTC > 100k Dec 31" NO
    (this is just negative risk arb, not pairs trading)
  - AVOID pairs based on "narrative correlation" (politics, related events)
  - If used, treat it as TWO independent directional bets, not a hedged position

  RECOMMENDED LIMITS:
  - Max pairs exposure: 10% of portfolio per pair
  - Hard stop-loss: close pair if spread widens 2x from entry
  - Max holding period: 30 days (correlation decays over time)
  - Only enter if structural link exists (same underlying, nested strikes)
  - Correlation floor: do not enter if historical correlation < 0.80
    """)


# =============================================================================
# 4. NEGATIVE RISK / MULTI-OUTCOME RISK ANALYSIS
# =============================================================================

@dataclass(frozen=True)
class NegativeRiskAnalysis:
    """
    "Negative risk" = buying all outcomes of a multi-outcome market for < $1.00.
    If prices sum to < 1.00, guaranteed profit of (1.00 - sum) per set.

    Reality: this almost never exists on liquid markets, and when it does,
    the execution risk of buying all outcomes simultaneously is the real cost.
    """
    outcome_prices: tuple  # prices of each outcome
    taker_fee: float = TAKER_FEE
    num_outcomes: int = 0

    def __post_init__(self):
        object.__setattr__(self, 'num_outcomes', len(self.outcome_prices))

    @property
    def price_sum(self) -> float:
        return sum(self.outcome_prices)

    @property
    def gross_profit_per_set(self) -> float:
        """Profit before fees if you buy one share of each outcome."""
        return 1.0 - self.price_sum

    @property
    def total_fees(self) -> float:
        """Fees for buying all outcomes as taker."""
        return sum(p * self.taker_fee for p in self.outcome_prices)

    @property
    def net_profit_per_set(self) -> float:
        return self.gross_profit_per_set - self.total_fees

    @property
    def min_mispricing_for_profit(self) -> float:
        """Minimum total mispricing needed to profit after fees."""
        return self.taker_fee * self.price_sum / (1 - self.taker_fee)

    def execution_risk_slippage(self, avg_slippage_pct: float = 0.01) -> float:
        """
        While buying outcome 1, outcomes 2-N may move against you.
        Expected slippage across N sequential purchases.
        """
        return sum(p * avg_slippage_pct for p in self.outcome_prices) * (self.num_outcomes - 1) / self.num_outcomes

    def leg_risk_partial_fill(self) -> float:
        """
        Worst case: you fill 1 of N outcomes but can't fill the rest.
        You're stuck with a single-outcome directional bet.
        Max loss = price of the filled outcome (if it resolves NO).
        """
        return max(self.outcome_prices)


def print_negative_risk():
    print("=" * 78)
    print("4. NEGATIVE RISK / MULTI-OUTCOME RISK ANALYSIS")
    print("=" * 78)

    print("""
  KEY RISKS:
  - Liquidity risk: cannot buy all outcomes simultaneously
  - Price movement while executing: outcome 3 moves while you buy outcome 1
  - Resolution disputes can leave you holding both sides
  - Partial fills: only 2 of 4 outcomes filled, now you have directional exposure
  - On liquid markets, mispricing < fee cost (no opportunity exists)

  THE EXECUTION PROBLEM:
  Buying 4 outcomes sequentially on a CLOB takes 4 separate transactions.
  Each transaction is VISIBLE to other participants. After your first buy,
  arbitrageurs see your pattern and front-run your remaining legs.
    """)

    print("  --- Multi-Outcome Profitability Analysis ---\n")

    examples = [
        ("2-outcome (binary)", (0.48, 0.49)),
        ("2-outcome (tight)",  (0.49, 0.50)),
        ("4-outcome (wide)",   (0.22, 0.23, 0.24, 0.25)),
        ("4-outcome (tight)",  (0.24, 0.25, 0.25, 0.24)),
        ("6-outcome",          (0.15, 0.16, 0.16, 0.17, 0.17, 0.15)),
    ]

    for label, prices in examples:
        nr = NegativeRiskAnalysis(outcome_prices=prices)
        print(f"  {label}: prices={[f'{p:.2f}' for p in prices]}")
        print(f"    Sum: ${nr.price_sum:.4f}  |  Gross: ${nr.gross_profit_per_set:+.4f}  |  "
              f"Fees: ${nr.total_fees:.4f}  |  Net: ${nr.net_profit_per_set:+.4f}")
        print(f"    Execution slippage est: ${nr.execution_risk_slippage():.4f}")
        print(f"    Partial fill risk (max): ${nr.leg_risk_partial_fill():.2f}")
        print(f"    Min mispricing needed:   ${nr.min_mispricing_for_profit:.4f}")
        print()

    print("""  VERDICT ON NEGATIVE RISK ARB:
  - Requires mispricing > ~3 cents (taker) to be profitable on a 2-outcome market
  - On 4+ outcome markets, need > 4 cents total mispricing
  - Liquid markets almost NEVER have this much mispricing
  - Execution risk (slippage + partial fills) can exceed the theoretical profit
  - Best on: new markets with thin books, markets with many outcomes (>4)

  RECOMMENDED LIMITS:
  - Only execute if net profit > 2x estimated slippage
  - Use LIMIT orders placed simultaneously (not sequential market orders)
  - Max capital per arb: 5% of portfolio (partial fill = directional exposure)
  - Time limit: cancel all unfilled legs after 30 seconds
  - Track fill rates: if < 80% of legs fill, strategy is not viable for that market
    """)


# =============================================================================
# 5. CALENDAR SPREAD RISK ANALYSIS
# =============================================================================

@dataclass(frozen=True)
class CalendarSpreadRisk:
    """
    Calendar spread: long a longer-dated contract, short a shorter-dated one
    (or vice versa) on the "same" event at different time horizons.

    Example: Long "BTC > 100k Dec 31" at $0.40, Short "BTC > 100k June 30" at $0.50.
    Thesis: June contract overpriced relative to December.

    Risk: June resolves first. If it resolves YES ($1.00), you owe $1.00 on short.
    Your long December contract is now uncertain -- you're stuck with naked exposure.
    """
    short_contract_price: float  # price of the shorter-dated contract (you're short)
    long_contract_price: float   # price of the longer-dated contract (you're long)
    position_size: float
    short_days_to_resolution: int
    long_days_to_resolution: int

    @property
    def entry_credit(self) -> float:
        """Net credit/debit at entry."""
        return self.short_contract_price - self.long_contract_price

    @property
    def max_loss_short_resolves_yes(self) -> float:
        """
        Short leg resolves YES: you owe $1.00 per share shorted.
        Long leg still outstanding -- worth somewhere in [0, 1].
        Worst case: long leg also goes to $0.
        """
        shares = self.position_size / self.short_contract_price
        short_loss = (1.0 - self.short_contract_price) * shares
        long_loss = self.position_size  # long goes to zero
        return short_loss + long_loss

    @property
    def max_loss_short_resolves_no(self) -> float:
        """
        Short leg resolves NO ($0): you profit on short.
        But if the event can still happen for the longer date,
        the long leg may also decline.
        Worst case: long also goes to zero.
        """
        shares_short = self.position_size / self.short_contract_price
        short_profit = self.short_contract_price * shares_short
        long_loss = self.position_size
        return long_loss - short_profit

    @property
    def liquidity_risk_ratio(self) -> float:
        """
        Longer-dated contracts typically have less liquidity.
        Ratio > 2 = significant liquidity risk.
        """
        # Heuristic: liquidity halves for every 3x increase in time horizon
        if self.short_days_to_resolution <= 0:
            return float('inf')
        return math.log(self.long_days_to_resolution / self.short_days_to_resolution + 1) + 1


def print_calendar_risks():
    print("=" * 78)
    print("5. CALENDAR SPREAD RISK ANALYSIS")
    print("=" * 78)

    print("""
  KEY RISKS:
  - Shorter-dated contract resolves FIRST: if against you, stuck with naked long
  - Liquidity differences: longer-dated contracts have wider spreads
  - Events can accelerate (early resolution = no time for long leg to work)
  - No true "roll" mechanism: each contract is independent
  - Settlement timing mismatch: short settles, long doesn't for months

  THE SEQUENTIAL RESOLUTION TRAP:
  Unlike equity calendar spreads where both options expire on known dates,
  prediction market calendars have ASYMMETRIC resolution. The short leg
  can resolve at any time (early news), leaving you with naked long exposure
  that you cannot hedge.
    """)

    print("  --- Calendar Spread Scenarios ---\n")

    spreads = [
        ("BTC >100k (30d short, 180d long)", 0.50, 0.40, 100, 30, 180),
        ("Fed cut (60d short, 120d long)",    0.45, 0.55, 100, 60, 120),
        ("Election (90d short, 180d long)",   0.52, 0.48, 100, 90, 180),
    ]

    for label, sp, lp, size, sd, ld in spreads:
        cs = CalendarSpreadRisk(
            short_contract_price=sp,
            long_contract_price=lp,
            position_size=size,
            short_days_to_resolution=sd,
            long_days_to_resolution=ld,
        )
        print(f"  {label}:")
        print(f"    Entry credit/debit: ${cs.entry_credit:+.2f} per share")
        print(f"    Max loss (short=YES): ${cs.max_loss_short_resolves_yes:.2f}")
        print(f"    Max loss (short=NO):  ${cs.max_loss_short_resolves_no:.2f}")
        print(f"    Liquidity risk ratio: {cs.liquidity_risk_ratio:.2f}x")
        print()

    print("""  VERDICT ON CALENDAR SPREADS:
  - HIGH RISK strategy due to sequential resolution
  - Only viable when you have strong view on TIMING, not just direction
  - Liquidity on longer-dated contracts is typically 3-5x worse
  - If short leg resolves against you, you have naked exposure with no hedge

  RECOMMENDED LIMITS:
  - Max calendar spread exposure: 5% of portfolio per spread
  - Only enter if long leg has daily volume > $10k
  - Hard stop: close long leg immediately if short resolves against you
  - Max duration mismatch: 3x (e.g., 30-day short, max 90-day long)
  - Pre-compute max loss and ensure it's < 3% of portfolio
    """)


# =============================================================================
# 6. EXECUTION RISK IN SYSTEMATIC STRATEGIES
# =============================================================================

@dataclass(frozen=True)
class ExecutionRiskModel:
    """
    Models execution risk on Polymarket's CLOB.

    Key insight: your rebalancing/trading patterns are VISIBLE to everyone.
    On a transparent order book, systematic strategies create predictable
    order flow that can be front-run.
    """
    order_size_usd: float
    typical_book_depth_usd: float  # depth at best bid/ask
    spread_bps: float = 200       # 2% spread typical
    latency_ms: float = 500       # round-trip to Polygon
    bot_competition: int = 5      # estimated competing bots

    @property
    def market_impact_pct(self) -> float:
        """
        Estimated price impact based on order size vs book depth.
        Simple linear impact model: impact = k * (size / depth)
        """
        k = 0.5  # empirical constant for thin prediction markets
        return k * (self.order_size_usd / self.typical_book_depth_usd)

    @property
    def expected_slippage_usd(self) -> float:
        return self.order_size_usd * self.market_impact_pct

    @property
    def front_running_risk_pct(self) -> float:
        """
        Probability that a competing bot front-runs your order.
        Higher with more bots and larger order sizes.
        """
        # Each bot has a chance of detecting and front-running
        per_bot_detection = min(0.3 * (self.order_size_usd / self.typical_book_depth_usd), 0.8)
        return 1 - (1 - per_bot_detection) ** self.bot_competition

    @property
    def total_execution_cost_pct(self) -> float:
        """Total cost: spread + impact + fees + front-running premium."""
        spread = self.spread_bps / 10000
        impact = self.market_impact_pct
        fee = TAKER_FEE
        front_run_premium = self.front_running_risk_pct * 0.01  # 1% extra when front-run
        return spread + impact + fee + front_run_premium

    def info_leakage_score(self, is_rebalancing: bool, is_periodic: bool) -> str:
        """
        Rate how much information your order pattern leaks.
        Rebalancing on a schedule is the MOST predictable pattern.
        """
        score = 0
        if is_rebalancing:
            score += 3  # rebalancing = selling winners, buying losers
        if is_periodic:
            score += 3  # periodic = time-predictable
        if self.order_size_usd > self.typical_book_depth_usd * 0.5:
            score += 2  # large relative to book = visible
        if self.bot_competition >= 5:
            score += 2  # more bots = more eyes on your orders

        levels = {
            (0, 2): "LOW -- orders blend into noise",
            (3, 5): "MEDIUM -- detectable by sophisticated bots",
            (6, 8): "HIGH -- you are the signal for other bots",
            (9, 10): "EXTREME -- guaranteed front-running",
        }
        for (lo, hi), label in levels.items():
            if lo <= score <= hi:
                return label
        return "UNKNOWN"


def print_execution_risks():
    print("=" * 78)
    print("6. EXECUTION RISK — THE BIG RISK NOBODY MENTIONS")
    print("=" * 78)

    print("""
  THE CORE PROBLEM:
  Rebalancing requires selling winners and buying losers. On thin prediction
  markets, your trades MOVE PRICES against you. Worse: on Polymarket's CLOB,
  your rebalancing pattern is VISIBLE TO EVERYONE.

  Your systematic rebalancing trades ARE the signal for other bots to:
  1. Front-run your buys (buy before you, sell to you at higher price)
  2. Fade your sells (wait for your sell to drop the price, buy cheaper)
  3. Infer your portfolio composition and strategy
    """)

    print("  --- Execution Cost by Order Size ---\n")

    depths = [500, 1000, 5000]
    sizes = [50, 100, 250, 500, 1000]

    for depth in depths:
        print(f"  Book depth: ${depth}")
        print(f"  {'Size':>8} {'Impact':>8} {'Slippage':>10} {'FrontRun%':>10} {'TotalCost':>10}")
        print(f"  {'-'*8} {'-'*8} {'-'*10} {'-'*10} {'-'*10}")
        for size in sizes:
            er = ExecutionRiskModel(
                order_size_usd=size,
                typical_book_depth_usd=depth,
            )
            print(f"  ${size:>7} {er.market_impact_pct:>7.1%} "
                  f"${er.expected_slippage_usd:>9.2f} "
                  f"{er.front_running_risk_pct:>9.0%} "
                  f"{er.total_execution_cost_pct:>9.1%}")
        print()

    print("  --- Information Leakage Analysis ---\n")

    scenarios = [
        ("Daily rebalance, large orders", True, True, 500, 1000),
        ("Weekly rebalance, small orders", True, True, 100, 1000),
        ("Event-driven trade, one-off",   False, False, 200, 1000),
        ("Grid order (standing limit)",    False, False, 50, 1000),
    ]

    for label, is_rebal, is_periodic, size, depth in scenarios:
        er = ExecutionRiskModel(order_size_usd=size, typical_book_depth_usd=depth)
        leakage = er.info_leakage_score(is_rebal, is_periodic)
        print(f"  {label:<40} -> {leakage}")

    print("""
  MITIGATION STRATEGIES:
  1. Use LIMIT orders (maker, 0% fee) instead of market orders
  2. RANDOMIZE rebalancing timing (+/- 1-3 days from schedule)
  3. SPLIT large orders into multiple smaller orders over hours
  4. Add random noise to order sizes (not exactly round numbers)
  5. Use ICEBERG orders if supported (show partial size)
  6. Rebalance based on THRESHOLD, not TIME (less predictable)
  7. Accept wider tracking error vs. target weights

  RECOMMENDED LIMITS:
  - Max single order: 20% of best-level book depth
  - Min time between orders in same market: 60 seconds
  - Randomize execution window: +/- 4 hours from ideal time
  - Max daily rebalancing volume: 5% of portfolio
    """)


# =============================================================================
# 7. PORTFOLIO-LEVEL SYSTEMATIC STRATEGY RISKS
# =============================================================================

@dataclass(frozen=True)
class PortfolioRiskModel:
    """
    Portfolio-level risk when running multiple systematic strategies.

    The danger: strategies that appear uncorrelated in backtests become
    highly correlated during market stress. This is the "correlation 1"
    problem -- when everything breaks, everything breaks together.
    """
    strategies: tuple  # (name, allocation_pct, expected_sharpe, max_drawdown_pct)
    total_capital: float

    def strategy_correlation_stress(self) -> float:
        """
        During stress, assume all strategy correlations go to 0.8.
        Portfolio vol = sqrt(sum(w^2 * vol^2) + 2 * sum(wi*wj*vol_i*vol_j*rho))
        Simplified: stress vol ~ individual vol * sqrt(rho + (1-rho)/N)
        """
        n = len(self.strategies)
        rho_stress = 0.8  # correlation during stress
        diversification_factor = math.sqrt(rho_stress + (1 - rho_stress) / n)
        return diversification_factor

    def min_strategies_for_diversification(self, target_factor: float = 0.5) -> int:
        """
        How many TRULY independent strategies needed to achieve target
        diversification factor?

        factor = sqrt(rho + (1-rho)/N) < target
        Solving: N > (1-rho) / (target^2 - rho)
        """
        rho_normal = 0.3  # normal correlation between strategies
        denominator = target_factor ** 2 - rho_normal
        if denominator <= 0:
            return 999  # impossible to achieve with this correlation
        return math.ceil((1 - rho_normal) / denominator)

    def portfolio_max_drawdown(self) -> float:
        """
        Worst-case portfolio drawdown assuming correlated strategy failure.
        """
        stress_factor = self.strategy_correlation_stress()
        weighted_dd = sum(
            (alloc / 100) * dd for _, alloc, _, dd in self.strategies
        )
        return weighted_dd * stress_factor

    def simultaneous_loss_probability(self, loss_threshold_pct: float = 0.05) -> float:
        """
        Probability that ALL strategies lose > threshold simultaneously.
        Under stress correlation of 0.8.
        """
        # Simplified: if each strategy has P(loss > threshold) and
        # they're correlated at 0.8, joint probability is much higher
        # than independent case
        n = len(self.strategies)
        # Heuristic: P(all lose) ~ P(one loses)^(1/stress_corr_factor)
        per_strategy_loss_prob = 0.10  # 10% chance of bad day for each
        stress_exponent = 1 / self.strategy_correlation_stress()
        return per_strategy_loss_prob ** stress_exponent


def print_portfolio_risks():
    print("=" * 78)
    print("7. PORTFOLIO-LEVEL SYSTEMATIC STRATEGY RISKS")
    print("=" * 78)

    print("""
  THE "EVERYTHING BREAKS" PROBLEM:
  When Polymarket has a platform-wide event (regulatory news, liquidity crisis,
  smart contract concern), ALL your strategies correlate to ~1.0:
  - Rebalancing strategy: can't rebalance because liquidity dries up
  - Grid trading: all orders filled on one side as prices gap
  - Pairs trading: all pairs decouple simultaneously
  - Negative risk arb: can't execute any leg

  BACKTESTED STRATEGIES vs. LIVE TRADING:
  - Backtests don't capture execution costs accurately
  - Backtests assume liquidity that may not exist
  - Backtests can't model information leakage / front-running
  - "Overfitting" to historical data is the #1 killer of systematic strategies
    """)

    strategies = (
        ("Rebalancing",     20, 0.8, 0.15),
        ("Grid Trading",    15, 0.5, 0.25),
        ("Pairs Trading",   10, 0.6, 0.30),
        ("Negative Risk",   20, 1.2, 0.10),
        ("Crypto Lead-Lag", 25, 1.5, 0.20),
        ("Info Edge",       10, 0.9, 0.25),
    )

    pm = PortfolioRiskModel(strategies=strategies, total_capital=10000)

    print("  --- Portfolio Composition ---\n")
    print(f"  {'Strategy':<20} {'Alloc%':>7} {'Sharpe':>7} {'MaxDD':>7} "
          f"{'$ at Risk':>10}")
    print(f"  {'-'*20} {'-'*7} {'-'*7} {'-'*7} {'-'*10}")
    for name, alloc, sharpe, dd in strategies:
        at_risk = pm.total_capital * (alloc / 100) * dd
        print(f"  {name:<20} {alloc:>6}% {sharpe:>6.1f} {dd:>6.0%} "
              f"${at_risk:>9,.0f}")

    stress_factor = pm.strategy_correlation_stress()
    portfolio_dd = pm.portfolio_max_drawdown()
    min_strats = pm.min_strategies_for_diversification()
    sim_loss_prob = pm.simultaneous_loss_probability()

    print(f"\n  Portfolio stress correlation factor: {stress_factor:.2f}")
    print(f"  Portfolio max drawdown (stress):     {portfolio_dd:.1%}")
    print(f"  Portfolio max drawdown ($):          ${pm.total_capital * portfolio_dd:,.0f}")
    print(f"  Min strategies for 50% diversification: {min_strats}")
    print(f"  P(all strategies lose >5% same day):   {sim_loss_prob:.1%}")

    print("""
  DIVERSIFICATION REALITY:
  - You need 5+ TRULY INDEPENDENT strategies for meaningful diversification
  - "Independent" means different venues, different signals, different timeframes
  - Running 5 variants of the same signal on different markets is NOT diversified
  - Platform risk (Polymarket down) correlates ALL Polymarket strategies at 1.0

  OVERFITTING CHECKLIST:
  - Did you test on out-of-sample data? (minimum 30% holdout)
  - Does your strategy have < 5 free parameters?
  - Does it work across multiple markets, not just the one you optimized on?
  - Is the edge explainable (not just "the backtest says so")?
  - Did you account for survivorship bias in market selection?
    """)


# =============================================================================
# 8. MASTER CIRCUIT BREAKER & LOSS LIMIT TABLE
# =============================================================================

CIRCUIT_BREAKERS = {
    "global": {
        "max_daily_loss_pct": 0.05,        # 5% of portfolio
        "max_daily_loss_usd": 500,          # hard dollar limit
        "max_drawdown_pct": 0.10,           # 10% from peak
        "max_consecutive_losses": 5,        # 5 losing trades in a row
        "cooldown_after_breach_min": 60,    # 1 hour cooldown
        "kill_switch_drawdown_pct": 0.15,   # 15% = stop everything, manual review
    },
    "rebalancing": {
        "max_rebalance_cost_pct": 0.005,    # stop if rebalance costs > 0.5% of portfolio
        "min_drift_threshold_pct": 0.10,    # don't rebalance until 10% drift
        "max_frequency_days": 7,            # no more than weekly
        "max_single_trade_pct": 0.03,       # 3% of portfolio per trade
        "use_maker_only": True,
    },
    "grid_trading": {
        "max_portfolio_allocation_pct": 0.15,  # 15% max in grids
        "grid_kill_price_high": 0.80,          # close grid if price > 0.80
        "grid_kill_price_low": 0.20,           # close grid if price < 0.20
        "min_grid_spacing": 0.10,              # 10 cents minimum
        "max_time_before_resolution_days": 14, # exit 14 days before resolution
        "max_loss_per_grid_pct": 0.02,         # 2% of portfolio per grid
    },
    "pairs_trading": {
        "max_portfolio_allocation_pct": 0.10,  # 10% per pair
        "spread_stop_loss_multiplier": 2.0,    # close if spread doubles
        "max_holding_period_days": 30,
        "min_correlation": 0.80,
        "max_pairs_concurrent": 3,
    },
    "negative_risk_arb": {
        "max_portfolio_allocation_pct": 0.05,  # 5% per arb attempt
        "min_net_profit_vs_slippage": 2.0,     # profit > 2x estimated slippage
        "max_execution_time_seconds": 30,      # cancel unfilled legs after 30s
        "min_fill_rate_pct": 0.80,             # need 80%+ legs filled
        "use_limit_orders": True,
    },
    "calendar_spreads": {
        "max_portfolio_allocation_pct": 0.05,  # 5% per spread
        "max_duration_mismatch_ratio": 3.0,    # short:long max 1:3
        "min_long_leg_daily_volume": 10000,    # $10k min daily volume
        "immediate_close_on_adverse_resolution": True,
        "max_loss_pct": 0.03,                  # 3% of portfolio
    },
    "execution": {
        "max_single_order_vs_depth_pct": 0.20,  # 20% of best level depth
        "min_time_between_orders_sec": 60,
        "randomize_execution_window_hours": 4,
        "max_daily_rebalance_volume_pct": 0.05, # 5% of portfolio
        "split_orders_above_usd": 200,          # split if > $200
    },
}


def print_circuit_breakers():
    print("=" * 78)
    print("8. MASTER CIRCUIT BREAKER & LOSS LIMIT TABLE")
    print("=" * 78)

    print("""
  These are the HARD LIMITS that the bot must enforce. No strategy is allowed
  to override these. The RiskManager must check every signal against these
  limits before routing to execution.

  HIERARCHY: Global limits > Strategy limits > Individual trade limits
    """)

    for category, limits in CIRCUIT_BREAKERS.items():
        print(f"\n  [{category.upper()}]")
        for key, value in limits.items():
            if isinstance(value, float) and value < 1:
                display = f"{value:.0%}" if "pct" in key else f"{value}"
            elif isinstance(value, bool):
                display = "YES" if value else "NO"
            else:
                display = str(value)
            label = key.replace("_", " ").title()
            print(f"    {label:<45} {display:>10}")

    print("""
  IMPLEMENTATION NOTES:
  1. Circuit breakers must be checked BEFORE order submission, not after
  2. Kill switch (15% drawdown) requires MANUAL intervention to reset
  3. Cooldown periods are NON-NEGOTIABLE -- no override, no bypass
  4. All limits should be loaded from config (not hardcoded) for tuning
  5. Every breach must trigger an alert (Discord/Telegram + log)
  6. Track time-in-breach: if >3 breaches/day, escalate to kill switch
    """)


# =============================================================================
# 9. POSITION SIZING RECOMMENDATIONS PER STRATEGY
# =============================================================================

SIZING_TABLE = """
POSITION SIZING RECOMMENDATIONS
================================

| Strategy          | Method         | Fraction   | Max Per Trade | Max Concurrent |
|-------------------|----------------|------------|---------------|----------------|
| Rebalancing       | Fixed-fraction | 3% of port | $30 on $1k    | N/A (portfolio)|
| Grid Trading      | Fixed-fraction | 1% / level | $10 / level   | 2 grids        |
| Pairs Trading     | Half-Kelly     | 5% / pair  | $50 / pair    | 3 pairs        |
| Negative Risk Arb | Fixed-fraction | 5% of port | $50 per arb   | 1 at a time    |
| Calendar Spread   | Fixed-fraction | 5% of port | $50 per spread| 2 spreads      |
| Crypto Lead-Lag   | Quarter-Kelly  | 2% / trade | $20 per trade | 5 open         |
| Info Edge         | Half-Kelly     | 3% / trade | $30 per trade | 5 open         |

Notes:
- All fractions based on $1,000 portfolio. Scale linearly.
- Kelly fractions reduced to quarter/half Kelly for safety.
- "Max Per Trade" is a HARD LIMIT regardless of Kelly output.
- Concurrent limits prevent concentration in one strategy type.
"""


def print_sizing():
    print("=" * 78)
    print("9. POSITION SIZING RECOMMENDATIONS")
    print("=" * 78)
    print(SIZING_TABLE)

    print("""  WHY QUARTER-KELLY (NOT FULL KELLY):
  - Full Kelly assumes perfect probability estimates (you don't have these)
  - Full Kelly has ~50% probability of 50% drawdown
  - Half Kelly: ~25% probability of 50% drawdown
  - Quarter Kelly: ~6% probability of 50% drawdown
  - On prediction markets, your edge estimate is UNCERTAIN, so go conservative

  THE KELLY FRACTION ADJUSTMENT:
    Adjusted Kelly = base_kelly * confidence_factor * (1 - platform_risk)

  Where:
    confidence_factor = how certain you are of your edge (0.3 to 0.8)
    platform_risk = risk of platform issues (0.05 for Polymarket)

  Example: Kelly says bet 20% of bankroll.
    Adjusted = 0.20 * 0.5 * 0.95 = 9.5% -> round down to 5% (quarter Kelly)
    """)


# =============================================================================
# 10. SUMMARY: WHAT WILL ACTUALLY KILL YOU
# =============================================================================

def print_summary():
    print("=" * 78)
    print("10. WHAT WILL ACTUALLY KILL YOU")
    print("=" * 78)

    print("""
  RANKED BY PROBABILITY * SEVERITY:

  1. TRANSACTION COSTS (P=100%, Severity=Medium)
     The 3% taker fee is a silent killer. On a $1,000 portfolio:
     - 10 round-trip trades/week = $60/week in fees = $3,120/year
     - That's 312% annual cost! Your strategies must generate >312% to break even.
     - FIX: Use maker orders (0% fee). Accept slower fills.

  2. OVERFITTING / BACKTEST DELUSION (P=70%, Severity=High)
     Most systematic strategies that look good in backtests fail live.
     - Rule of thumb: expect 50% of backtest performance in live trading.
     - FIX: Out-of-sample testing, <5 parameters, explainable edge.

  3. PLATFORM RISK (P=10%, Severity=Critical)
     Polymarket could: get regulated, have a smart contract bug, lose liquidity.
     - Your entire portfolio is on ONE platform.
     - FIX: Cap Polymarket exposure at 50% of total trading capital.
     - Keep 50% in funding rate arb or other non-platform-dependent strategies.

  4. EXECUTION RISK / FRONT-RUNNING (P=50%, Severity=Medium)
     Your rebalancing pattern is visible on the CLOB.
     - Estimated cost: 0.5-2% per rebalance from adverse selection.
     - FIX: Randomize timing, use limit orders, split orders.

  5. CORRELATION SPIKE (P=20%, Severity=High)
     All your "diversified" strategies fail simultaneously.
     - Typically triggered by: regulatory news, platform outage, market crash.
     - FIX: Global circuit breakers, kill switch at 15% drawdown.

  6. POSITION SIZING ERROR (P=30%, Severity=High)
     Betting too large on uncertain edges.
     - Full Kelly with wrong probability estimates = ruin.
     - FIX: Quarter Kelly maximum, hard dollar limits per trade.

  7. LIQUIDITY ILLUSION (P=40%, Severity=Medium)
     Thin order books look liquid until you try to trade size.
     - A $500 market order on a $5k daily volume market can move price 5-10%.
     - FIX: Max order size = 20% of best-level depth. Check depth before ordering.

  THE GOLDEN RULES:
  +---------------------------------------------------------------------+
  | 1. Use MAKER orders (0% fee) for all systematic strategies          |
  | 2. Never risk >5% of portfolio on a single trade                    |
  | 3. Kill switch at 15% drawdown -- no exceptions                     |
  | 4. Randomize execution timing to prevent front-running              |
  | 5. Expect 50% of backtest performance in live trading               |
  | 6. Keep 50% of capital outside any single platform                  |
  | 7. If unsure about edge, reduce position size, don't skip the trade |
  +---------------------------------------------------------------------+
    """)


# =============================================================================
# MAIN
# =============================================================================

def main():
    print()
    print("*" * 78)
    print("  SYSTEMATIC STRATEGY RISK ANALYSIS")
    print("  Polymarket + Crypto Trading Bot — March 2026")
    print("  Quantified Risks, Position Limits, and Circuit Breakers")
    print("*" * 78)
    print()

    print_rebalancing_risks()
    print()
    print_grid_risks()
    print()
    print_pairs_risks()
    print()
    print_negative_risk()
    print()
    print_calendar_risks()
    print()
    print_execution_risks()
    print()
    print_portfolio_risks()
    print()
    print_circuit_breakers()
    print()
    print_sizing()
    print()
    print_summary()


if __name__ == "__main__":
    main()
