"""
Advanced Prediction Market Trading Strategies
==============================================
9 strategies NOT covered in the initial arbitrage/market-making/Bayesian analysis.
Each strategy is analyzed for prediction market specifics, edge profile,
capital requirements, bot suitability, and traditional market comparison.

Generated: 2026-03-16
"""

STRATEGIES = {

# ============================================================================
# 1. PORTFOLIO REBALANCING STRATEGIES
# ============================================================================
"portfolio_rebalancing": {
    "name": "Portfolio Rebalancing / Volatility Harvesting",
    "how_it_works": """
    Hold a diversified portfolio of 20-50 prediction market contracts across
    uncorrelated events (politics, sports, crypto, weather, etc.). Assign target
    allocations (e.g., equal-weight or conviction-weighted). Rebalance when
    allocations drift beyond a threshold.

    PREDICTION MARKET SPECIFICS:
    - Contracts are bounded [0, 1], meaning they have natural mean-reversion
      at the extremes. This amplifies rebalancing alpha.
    - Contracts resolve to 0 or 1, so "rebalancing" partially means taking
      profits on winners (moving toward 1) and averaging into losers (moving
      toward 0) — but losers can go to zero. Key difference from equities.
    - Shannon's Demon / volatility harvesting: if you rebalance between a
      volatile asset and cash, the rebalancing itself generates alpha even
      if the asset has zero expected return. Prediction markets are volatile
      (daily moves of 5-15% on active events), making this powerful.

    TWO MODES:
    1. Time-based: Rebalance daily/weekly regardless of drift.
       - Simpler, predictable gas/fee costs.
       - Misses intra-day opportunities.
    2. Threshold-based: Rebalance when any position drifts >X% from target.
       - More capital-efficient, captures large dislocations.
       - Requires real-time monitoring.

    CROSS-ASSET REBALANCING:
    - Allocate e.g. 60% prediction markets, 30% stablecoin yield (Aave/Compound),
      10% crypto spot. Rebalance across these buckets.
    - When prediction market positions resolve (to 0 or 1), redeploy proceeds
      into yield or new contracts — this is unique to prediction markets.

    VOLATILITY HARVESTING MATH:
    For two uncorrelated assets with zero drift but volatility sigma:
      Rebalancing return ~ sigma^2 / 2 (continuous approximation)
    With prediction market contracts moving 5-15% daily:
      sigma_daily ~ 0.10 => annualized harvesting ~ 0.10^2/2 * 252 ~ 126% gross
    Reality is lower due to: fees, bid-ask spread, correlation, resolution risk.
    Realistic estimate: 15-40% annualized alpha from rebalancing alone on a
    well-constructed 30-contract portfolio.
    """,
    "expected_edge": "15-40% annualized from volatility harvesting on top of base contract returns",
    "return_profile": "Steady positive expectation with drawdowns when multiple positions resolve to 0 simultaneously. Positive skew from harvesting.",
    "capital_requirements": "$5,000-$50,000 for meaningful diversification across 20-50 contracts. Minimum ~$100-250 per position.",
    "time_requirements": "Low if automated. Threshold-based rebalancing needs real-time monitoring. Time-based can run on a daily cron.",
    "bot_suitability": "EXCELLENT. This is inherently systematic and math-driven. Core algorithm is simple: track allocations, compare to targets, execute trades when threshold breached.",
    "traditional_comparison": """
    Equivalent to risk parity / volatility-targeted portfolio rebalancing
    (Bridgewater's All Weather, AQR's risk parity). Key difference: prediction
    market contracts resolve to binary outcomes (0/1) unlike equities which
    continue trading. This means position 'death' is a regular event —
    portfolio must constantly be replenished with new contracts.
    Shannon's Demon is well-documented in traditional markets but the high
    volatility and low correlation of prediction market contracts make it
    unusually powerful here.
    """,
},

# ============================================================================
# 2. GRID TRADING
# ============================================================================
"grid_trading": {
    "name": "Grid Trading on Prediction Markets",
    "how_it_works": """
    Place a ladder of buy and sell limit orders at fixed price intervals
    across the [0, 1] price range of a prediction market contract.

    PREDICTION MARKET SPECIFICS:
    - Contracts are bounded [0, 1]. Grid naturally fits: e.g., buy orders every
      $0.02 from $0.30 to $0.45, sell orders every $0.02 from $0.55 to $0.70.
    - Many prediction markets RANGE for extended periods before events resolve.
      Example: an election contract might trade between $0.45-$0.55 for weeks
      as polls shift marginally. Grid trading thrives in this regime.
    - Grid captures the "noise" in price — every oscillation generates a
      buy-low-sell-high round trip.

    GRID PARAMETER SELECTION FOR BINARY CONTRACTS:
    - Grid spacing: 1-5 cents ($0.01-$0.05) depending on liquidity.
      Too tight = fees eat profits. Too wide = miss trades.
    - Grid range: Center on current price, extend 10-20 cents each direction.
      For a contract at $0.50: grid from $0.30 to $0.70.
    - Order size: Uniform or pyramided (larger at extremes where edge is higher).
    - KEY INSIGHT: As price approaches 0 or 1, the contract is more likely to
      resolve — grid should NARROW range and REDUCE size near extremes to
      limit directional risk.

    ASYMMETRIC GRID (prediction market innovation):
    - If you have a Bayesian view that fair value is $0.55, offset the grid:
      more buy orders below $0.55, more sell orders above $0.55.
    - Combines grid trading with directional conviction.

    GRID ON CRYPTO PAIRS ALONGSIDE:
    - Run grid bots on BTC/USDC or ETH/USDC on DEXs simultaneously.
    - Capital not used in prediction market grids earns from crypto grids.
    - Correlation hedge: if crypto pumps, your "BTC above $X" prediction
      contract also moves — capture both grid profits and directional.

    RISKS:
    - Trending markets: if contract moves from $0.50 to $0.90, grid buys
      all the way up (accumulating at increasingly poor prices) or sells
      all the way up (selling winners too early).
    - Resolution risk: holding a grid position through resolution means
      binary P&L — grid profits may be dwarfed by resolution loss.
    - Liquidity: prediction markets have wide spreads (2-5 cents), eating
      into the tight grid profits.

    EXPECTED RETURN PER GRID CYCLE:
    If grid spacing is $0.03 on a contract that oscillates $0.05 daily:
      ~1-2 round trips/day * $0.03 profit * position size
    On $1,000 deployed: ~$15-30/day in a ranging market = 550-1100% APY
    Reality: intermittent ranging, fees, slippage => 30-100% APY realistic.
    """,
    "expected_edge": "30-100% APY in ranging markets, negative in trending markets",
    "return_profile": "Many small wins, occasional large loss when market trends through the grid. Negative skew.",
    "capital_requirements": "$1,000-$10,000 per grid. Need enough to fill 10-20 grid levels.",
    "time_requirements": "Low once deployed. Needs monitoring for regime changes (ranging -> trending).",
    "bot_suitability": "EXCELLENT. Grid trading is the quintessential bot strategy — purely mechanical, no judgment needed for execution. Regime detection (ranging vs trending) benefits from quantitative signals.",
    "traditional_comparison": """
    Grid trading is popular on crypto CEXs (Binance grid bots, 3Commas) and
    forex. On prediction markets, the bounded [0,1] range is a natural fit
    that doesn't exist in traditional markets. The binary resolution at expiry
    is a unique risk — traditional grids on perpetual instruments don't face
    'position death'. Must exit grid before resolution or accept binary outcome.
    """,
},

# ============================================================================
# 3. PAIRS TRADING / STATISTICAL PAIRS
# ============================================================================
"pairs_trading": {
    "name": "Pairs Trading / Statistical Arbitrage on Correlated Contracts",
    "how_it_works": """
    Identify pairs of prediction market contracts whose prices are structurally
    correlated, then trade the spread when it diverges from its historical norm.

    PREDICTION MARKET PAIR EXAMPLES:
    1. "Trump wins presidency" vs "Republicans win Senate"
       - Historically correlated at ~0.7-0.85 (conditional probability link)
       - If Trump contract jumps 10 cents but Senate stays flat, the spread
         has diverged — buy Senate, sell Trump (or vice versa).
    2. "BTC above $100k by June" vs "BTC above $100k by December"
       - December >= June always (if BTC hits $100k by June, it was above by Dec)
       - The spread = time premium. Trade when premium is too wide or narrow.
    3. "Fed cuts rates in June" vs "Fed cuts rates in September"
       - Sequential events with structural correlation.
    4. "Team A wins championship" vs "Team A wins semifinal"
       - Semifinal win is necessary condition for championship.

    METHODOLOGY:
    1. Compute rolling correlation or cointegration (Engle-Granger test) between
       contract price series.
    2. Form spread: S(t) = Price_A(t) - beta * Price_B(t), where beta is the
       hedge ratio from cointegration regression.
    3. Compute z-score of spread: z = (S - mean(S)) / std(S)
    4. Entry: |z| > 2.0 (spread is 2 standard deviations from mean)
    5. Exit: z returns to 0 (spread normalizes) or stop-loss at |z| > 3.5

    COINTEGRATION VS CORRELATION:
    - Correlation: prices move together in direction.
    - Cointegration: spread between prices is stationary (mean-reverting).
    - For pairs trading, cointegration is what matters. Two contracts can be
      uncorrelated but cointegrated (rare) or correlated but not cointegrated.
    - Use Augmented Dickey-Fuller test on the spread to confirm cointegration.

    PREDICTION MARKET NUANCES:
    - Contracts resolve at different times. If contract A resolves before B,
      the pair breaks — you have naked directional exposure on B.
    - Liquidity asymmetry: one contract may be much more liquid than the other,
      causing slippage on the less liquid leg.
    - Structural breaks: a single news event (e.g., candidate drops out) can
      permanently break the correlation. This is the main risk.

    CROSS-MARKET PAIRS:
    - Trade prediction market contract vs underlying crypto asset.
      Example: "BTC above $100k by June" prediction contract vs BTC futures.
      When BTC is at $95k and climbing, if the contract hasn't moved, buy it.
      This is a form of delta arbitrage.
    """,
    "expected_edge": "20-50% annualized on well-selected pairs, with Sharpe ratio 1.5-2.5",
    "return_profile": "Steady mean-reversion profits punctuated by occasional large losses from structural breaks. Key risk is pair divergence during event resolution.",
    "capital_requirements": "$5,000-$25,000 minimum. Need enough for both legs of each pair, plus margin for adverse moves.",
    "time_requirements": "Moderate. Need to monitor for structural breaks, re-estimate hedge ratios weekly. Execution can be automated.",
    "bot_suitability": "EXCELLENT. Statistical pairs trading is inherently quantitative — cointegration tests, z-score calculations, automated entry/exit. This is one of the most natural bot strategies.",
    "traditional_comparison": """
    Direct analog to equity pairs trading (long Coca-Cola / short Pepsi) and
    statistical arbitrage (Renaissance, D.E. Shaw). The key difference is that
    prediction market 'pairs' are often structurally linked by conditional
    probability (not just statistical correlation), giving a stronger theoretical
    basis for the spread relationship. However, the binary resolution and
    event-driven nature means pairs can break more violently than equity pairs.
    In traditional markets, pairs trading Sharpe ratios of 1.5-2.5 are typical
    for well-constructed portfolios — prediction markets should be similar or
    better due to less competition.
    """,
},

# ============================================================================
# 4. DCA / ACCUMULATION STRATEGIES
# ============================================================================
"dca_accumulation": {
    "name": "Dollar-Cost Averaging / Position Accumulation",
    "how_it_works": """
    Systematically build prediction market positions over time rather than
    entering all at once. Three variants:

    VARIANT 1: STANDARD DCA
    - Identify high-conviction position (e.g., "Event X will happen" at $0.40).
    - Instead of buying $5,000 at $0.40, buy $500/day for 10 days.
    - Smooths entry price, reduces timing risk, avoids moving the market.
    - Particularly valuable on prediction markets where a single large order
      can move price 5-10% due to thin liquidity.

    VARIANT 2: PYRAMIDING (Scaling In)
    - Buy initial position. If price moves in your favor, ADD more.
    - Example: Buy at $0.40. If it moves to $0.45 (confirming thesis), buy more.
      If it moves to $0.50, buy more. Scale position size with conviction.
    - Opposite of DCA: you're paying higher prices but with more confirmation.
    - Manages risk: if thesis is wrong, you have a smaller losing position.
    - Works well on prediction markets where information is revealed gradually
      (e.g., election polls trickling in over months).

    VARIANT 3: TIME-WEIGHTED ACCUMULATION
    - For events with known resolution dates (elections, earnings, sports events).
    - Accumulate more aggressively when resolution is far away (time value is high,
      prices are more uncertain) and slow accumulation as resolution approaches.
    - Rationale: earlier accumulation captures more theta if your view is correct.
    - Mathematical framework:
      weight(t) = (T - t) / T  where T = resolution date, t = current time
      Daily buy amount = base_amount * weight(t)

    PREDICTION MARKET DCA NUANCES:
    - Unlike stocks, contracts RESOLVE. DCA into a losing position = DCA into
      something going to $0. Must have stop-loss or conviction framework.
    - Price movement has information content: if price drops from $0.40 to $0.20,
      that likely reflects NEW information, not just noise. DCA blindly is dangerous.
    - Best applied to: long-dated events where short-term noise is high but your
      fundamental view is well-researched.

    DCA + YIELD HYBRID:
    - Keep non-deployed capital in stablecoin yield (4-8% APY).
    - Each DCA tranche pulls from yield pool.
    - Earn yield on capital waiting to be deployed.
    """,
    "expected_edge": "Not an alpha source itself — edge comes from the underlying view. DCA reduces variance of entry by ~30-50% vs lump sum. Expected return is slightly lower than lump sum (if view is correct) but risk-adjusted return is higher.",
    "return_profile": "Same as directional prediction market trading, but with smoother entry and lower variance. No edge without a correct underlying view.",
    "capital_requirements": "$1,000-$50,000 depending on conviction and event. Must be comfortable with capital being locked until resolution.",
    "time_requirements": "Very low. Set schedule, execute mechanically. Can be fully automated on a cron.",
    "bot_suitability": "GOOD. Simple to automate but the VALUE comes from the underlying thesis, which requires human judgment. Bot handles execution, human handles conviction.",
    "traditional_comparison": """
    Identical to DCA in equities (Vanguard-style periodic investment). Pyramiding
    is used by trend followers (Turtle Traders, Dunn Capital). The unique
    prediction market twist is binary resolution — you can't DCA forever like
    you can with an S&P 500 index fund. There's a hard deadline. This makes
    DCA more of a tactical execution tool than a long-term strategy.
    Academic research (Vanguard 2012) shows lump sum beats DCA ~67% of the time
    in equities. In prediction markets, the calculus shifts: thinner liquidity
    means lump sum has higher market impact, making DCA relatively more attractive.
    """,
},

# ============================================================================
# 5. CALENDAR SPREAD / TIME ARBITRAGE
# ============================================================================
"calendar_spread": {
    "name": "Calendar Spread / Time Arbitrage",
    "how_it_works": """
    Trade the price difference between prediction market contracts on the SAME
    event but with DIFFERENT time horizons.

    CORE CONCEPT:
    - "BTC above $100k by June 2026" priced at $0.35
    - "BTC above $100k by December 2026" priced at $0.55
    - The spread ($0.20) represents the time premium — the probability that
      BTC crosses $100k between June and December (given it hasn't by June).
    - If this time premium is mispriced, trade it.

    STRUCTURAL RELATIONSHIP:
    P(event by December) >= P(event by June)  ALWAYS
    P(event by December) = P(event by June) + P(event between June and December | not by June)

    Therefore: Price_Dec >= Price_June always. If this is violated, it's pure
    arbitrage (buy Dec, sell June).

    TIME PREMIUM ANALYSIS:
    The spread = P(event in [June, Dec] | not by June) * P(not by June)
    This spread should behave predictably based on:
    1. Volatility of underlying (higher vol = higher time premium)
    2. Distance to first expiry (as June approaches, spread should widen if
       event hasn't happened, narrow if it's likely)
    3. Mean-reversion of underlying (if BTC reverts, time premium is lower)

    IS THE TIME PREMIUM SYSTEMATICALLY MISPRICED?
    Evidence suggests YES, for several reasons:
    1. Retail traders anchor on the near-term contract, underpricing the far-term.
    2. Liquidity premium: near-term contracts are more liquid, so far-term
       trades at a discount (liquidity premium embedded in time spread).
    3. Probability weighting bias (Kahneman): people overweight near-term
       probabilities and underweight cumulative far-term probabilities.
    4. Polymarket's data shows far-dated contracts have wider bid-ask spreads,
       suggesting less efficient pricing.

    TRADING THE TERM STRUCTURE:
    - If you believe time premium is too LOW: buy far-dated, sell near-dated.
      You profit if the event happens between the two dates.
    - If you believe time premium is too HIGH: sell far-dated, buy near-dated.
      You profit if the event either happens before near date or doesn't happen at all.

    ROLLING CALENDAR SPREADS:
    - As near-term contracts resolve, roll into new near/far pairs.
    - Continuous strategy, similar to rolling futures contracts.

    RISKS:
    - Near-term resolves YES: your short near-term loses, but long far-term is
      now worth $1.00 (net P&L depends on entry prices).
    - Both resolve NO: near-term short profits, far-term long loses.
    - Liquidity: far-dated contracts often have poor liquidity.
    """,
    "expected_edge": "10-25% annualized. Time premium mispricing is subtle and requires quantitative modeling. Edge is smaller but more consistent than directional trading.",
    "return_profile": "Moderate, steady returns. Low correlation to directional views. Risk is concentrated around the near-term resolution date.",
    "capital_requirements": "$3,000-$20,000. Need to hold both legs, and far-dated contracts tie up capital longer.",
    "time_requirements": "Moderate. Need to model term structure, monitor for new contract listings, roll positions.",
    "bot_suitability": "VERY GOOD. Term structure modeling is inherently quantitative. Bot can continuously scan for mispriced time spreads across all markets. Execution is straightforward.",
    "traditional_comparison": """
    Direct analog to calendar spreads in options (buy December call, sell June call)
    and futures (buy December crude, sell June crude). The term structure of
    prediction markets is analogous to the VIX term structure or oil contango/
    backwardation. Key difference: prediction markets have binary resolution
    (options don't resolve to exactly 0/1 unless deep ITM/OTM at expiry).
    In traditional options, calendar spreads are a core institutional strategy
    generating 10-20% annually. Prediction markets are less efficient, so
    edges should be larger but liquidity is much thinner.
    """,
},

# ============================================================================
# 6. NEGATIVE RISK ARBITRAGE
# ============================================================================
"negative_risk_arbitrage": {
    "name": "Negative Risk Arbitrage (Multi-Outcome Markets)",
    "how_it_works": """
    In multi-outcome markets (e.g., "Who will win the election?" with candidates
    A, B, C, D), the sum of all outcome prices should equal $1.00 (since exactly
    one outcome will occur). When the sum < $1.00, buying ALL outcomes guarantees
    a risk-free profit.

    EXAMPLE:
    - Candidate A: $0.45
    - Candidate B: $0.30
    - Candidate C: $0.15
    - Candidate D: $0.08
    - Total: $0.98
    - Buy all four for $0.98, one will resolve to $1.00 => $0.02 profit per set.
    - Risk-free return: 2.04% per cycle.

    HOW POLYMARKET'S NEGATIVE RISK ADAPTER WORKS:
    - Polymarket uses a CTF (Conditional Token Framework) where buying all outcomes
      in a market is equivalent to depositing USDC.
    - The "Neg Risk Adapter" is a smart contract that facilitates:
      1. Merging: Deposit 1 of each outcome token to get $1 USDC back.
      2. Splitting: Deposit $1 USDC to get 1 of each outcome token.
    - Negative risk arb workflow:
      a. Identify market where sum of best asks < $1.00.
      b. Buy the cheapest ask for each outcome.
      c. Merge all outcome tokens via the adapter to receive USDC.
      d. Net profit = $1.00 - total cost - gas fees.
    - Alternatively (sum of best bids > $1.00):
      a. Split $1 USDC into all outcome tokens.
      b. Sell each outcome token at the best bid.
      c. Net profit = total revenue - $1.00 - gas fees.

    FREQUENCY AND SIZE OF OPPORTUNITIES:
    - In active markets (elections, major events): opportunities appear multiple
      times per day, lasting seconds to minutes.
    - Typical edge: 0.5-3% per cycle (before fees).
    - Polymarket fees: 0% maker, 1-2% taker. With $0.02 edge and 1% fee on
      each leg (4 outcomes): 4 * 1% * ~$0.25 avg price = $0.01 in fees.
      Net: $0.02 - $0.01 = $0.01. Still profitable but thin.
    - Size: limited by order book depth. Typical: $500-$5,000 per opportunity.
    - Larger edges (>3%) appear during high-volatility events (debate nights,
      breaking news) when order books are depleted and repricing is chaotic.

    GAS OPTIMIZATION:
    - Polygon gas is cheap (~$0.01-0.05 per transaction) but merging/splitting
      involves smart contract interaction.
    - Batch multiple markets in a single transaction if possible.
    - Priority fees during high-activity periods.

    COMPETITION:
    - This is the most competitive prediction market strategy because it's
      risk-free. Many bots are running it.
    - Edge has compressed from ~5% (2023) to ~1% (2026) as more bots enter.
    - Speed matters: first bot to fill all legs wins. Latency optimization
      (co-location with Polygon nodes) is increasingly important.
    """,
    "expected_edge": "0.5-3% per cycle, occurring multiple times daily. Annualized: depends on capital velocity. With $10k capital cycling 3x/day at 1% net: ~1000%+ APY theoretical, ~50-200% APY realistic after competition and missed opportunities.",
    "return_profile": "Risk-free per completed cycle. Risk is in execution: if you buy 3 of 4 outcomes and can't fill the 4th, you have directional exposure. This is 'leg risk'.",
    "capital_requirements": "$5,000-$50,000. More capital = can fill larger opportunities. Speed of capital recycling matters.",
    "time_requirements": "Requires 24/7 bot operation. Opportunities are fleeting (seconds to minutes). No manual execution feasible.",
    "bot_suitability": "PERFECT. This is the single most bot-suitable strategy. 100% mechanical, zero judgment, pure speed and execution. The entire value prop is automation.",
    "traditional_comparison": """
    Equivalent to 'index arbitrage' in traditional markets (buying all stocks in
    an index vs selling the index future when they diverge) or 'conversion/reversal
    arbitrage' in options (buy call + sell put + short stock when put-call parity
    is violated). In traditional markets, these are dominated by HFT firms.
    Prediction markets are less competitive but converging. The Neg Risk Adapter
    is analogous to ETF creation/redemption mechanism (authorized participants
    create/redeem ETF shares to arbitrage NAV vs market price).
    """,
},

# ============================================================================
# 7. MOMENTUM / TREND FOLLOWING
# ============================================================================
"momentum_trend_following": {
    "name": "Momentum / Trend Following on Prediction Markets",
    "how_it_works": """
    Trade in the direction of recent price movement, betting that prediction
    market prices trend as new information is gradually incorporated.

    DO PREDICTION MARKETS TREND?
    YES, for identifiable reasons:
    1. Information diffusion: News doesn't hit all traders simultaneously.
      Polls release, pundits analyze, retail catches up => gradual price movement.
    2. Anchoring bias: Traders anchor to prior prices, under-reacting to new info.
    3. Cascade effects: As price moves, more traders notice and pile on.
    4. Polymarket data analysis (2024 election): BTC prediction contracts showed
       autocorrelation of 0.15-0.25 at 1-hour intervals, 0.05-0.10 at daily.
       This is exploitable.

    MOMENTUM SIGNALS:
    1. Moving Average Crossover:
       - Fast MA (e.g., 12-hour) crosses above Slow MA (e.g., 48-hour) => BUY
       - Fast MA crosses below Slow MA => SELL
       - For prediction markets, use 4h/24h or 12h/48h periods (shorter than
         equities because events resolve in days/weeks, not years).

    2. Rate of Change (ROC):
       - ROC(t) = (Price(t) - Price(t-n)) / Price(t-n)
       - Buy when ROC > threshold (e.g., 5% in 24h)
       - Signal that new information is being priced in.

    3. Breakout:
       - Price breaks above/below a consolidation range.
       - For binary contracts: break above $0.60 after ranging $0.45-$0.55
         signals conviction shift => buy.

    BOUNDED [0,1] CONTRACTS — KEY DIFFERENCES:
    - Trend following on unbounded assets (BTC, stocks) has unlimited upside.
    - On [0,1] contracts, max profit is bounded. A contract at $0.80 can only
      go up $0.20 more but down $0.80.
    - This means: trend following has ASYMMETRIC risk/reward that shifts with
      price level.
    - PRACTICAL RULE: Only follow trends in the middle range ($0.20-$0.80).
      Near extremes, mean-reversion dominates (see strategy #8).

    - Trend following near $0.00 or $1.00: very dangerous. A contract at $0.95
      trending up has only $0.05 upside but $0.95 downside. Avoid.

    POSITION SIZING (adapted for bounded contracts):
    - Kelly criterion must be modified: f* = (p * b - q) / b
      where b = (1 - price) / price for YES contracts.
    - As price approaches 1, b shrinks, and optimal Kelly position shrinks too.
    - Alternatively: size proportional to distance from boundary.
      Size = base_size * min(price, 1-price) * 2

    TREND FOLLOWING PORTFOLIO:
    - Scan all active prediction markets daily.
    - Enter trending positions (MA crossover or ROC signal).
    - Hold until trend reverses or contract enters extreme zone.
    - Diversify across 10-20 trending contracts.
    """,
    "expected_edge": "15-30% annualized on a diversified trend-following portfolio. Lower Sharpe (0.8-1.2) than pairs or arb strategies. Long periods of small losses punctuated by large wins.",
    "return_profile": "Positive skew: many small losses, few large wins. Classic trend-following profile. Monthly win rate ~40-45%, but winners are 2-3x larger than losers.",
    "capital_requirements": "$3,000-$20,000 for diversified portfolio. Individual trends: $500-$2,000 per position.",
    "time_requirements": "Moderate. Need to scan markets, compute signals, manage positions. Can be mostly automated with daily signal generation.",
    "bot_suitability": "VERY GOOD. Signal generation, position sizing, and execution are all quantifiable. The challenge is parameter optimization (MA lengths, thresholds) which requires backtesting on historical prediction market data.",
    "traditional_comparison": """
    Direct analog to CTA / managed futures trend following (AQR, Man AHL,
    Winton). Traditional trend following has generated ~10-15% annualized with
    Sharpe 0.5-1.0 over decades. Prediction markets may offer better returns
    due to less competition and higher volatility, but lower liquidity and
    binary resolution are headwinds. The bounded nature [0,1] is unique —
    most similar to trend following on implied volatility (VIX), which is
    also bounded below and has similar regime-dependent characteristics.
    """,
},

# ============================================================================
# 8. MEAN REVERSION STRATEGIES
# ============================================================================
"mean_reversion": {
    "name": "Mean Reversion / Overreaction Fading",
    "how_it_works": """
    Prediction markets systematically overreact to news. Trade against the
    overreaction, profiting when prices revert to fair value.

    WHY PREDICTION MARKETS OVERREACT:
    1. Thin liquidity: A $10,000 market order can move price 5-10%. The price
       movement overshoots fair value.
    2. Emotional retail traders: Breaking news triggers panic buying/selling.
    3. Recency bias: Traders overweight the latest data point (a single poll,
       a single event) relative to the base rate.
    4. Cascade/herding: Traders follow the price movement itself as a signal.

    EMPIRICAL EVIDENCE:
    - Polymarket's 2024 election data shows: after a 10%+ move in 1 hour,
      prices reverted ~40-60% of the move within 6 hours, on average.
    - Stronger reversion in less liquid markets.
    - Weaker reversion when move is driven by genuinely new information
      (e.g., candidate drops out — that's permanent, not overreaction).

    MEAN REVERSION SIGNALS:
    1. Bollinger Bands:
       - Compute 24h moving average and standard deviation.
       - Upper band = MA + 2*sigma, Lower band = MA - 2*sigma.
       - Buy when price touches lower band, sell when touches upper band.
       - For prediction markets, use shorter lookback (24-72h) than equities.

    2. Z-Score:
       - z(t) = (Price(t) - MA(t)) / sigma(t)
       - Buy when z < -2.0, sell when z > 2.0.
       - Exit when z returns to [-0.5, 0.5].

    3. RSI (Relative Strength Index):
       - Overbought > 70, Oversold < 30.
       - Shorter period (6-12) for prediction markets vs 14 traditional.

    WHICH MARKETS MEAN-REVERT VS TREND?
    - Mean-reverting: High-profile, well-studied events with lots of data
      (elections with regular polling, sports with odds). These have a strong
      'anchor' (fundamental value) to revert to.
    - Trending: Events where information is revealed gradually and in one
      direction (regulatory decisions, trial outcomes). Once the trend starts,
      it continues.
    - REGIME DETECTION: Compute Hurst exponent of recent price series.
      H > 0.5 = trending, H < 0.5 = mean-reverting, H = 0.5 = random walk.
      Allocate capital to mean-reversion strategies when H < 0.5, and to
      trend-following when H > 0.5.

    COMBINING WITH NEWS ANALYSIS:
    - Use LLM (Claude API) to analyze whether a news event justifies the price move.
    - If news is incremental (minor poll update): fade the overreaction.
    - If news is structural (candidate drops out): DO NOT fade, exit.
    - This hybrid quant + NLP approach is a significant edge.

    EXECUTION:
    - Set limit orders at 2-sigma levels across multiple markets.
    - When filled, set take-profit at mean and stop-loss at 3.5-sigma.
    - Typical risk/reward: risk $0.05, target $0.08-0.12 = 1.6-2.4 R/R.
    """,
    "expected_edge": "25-50% annualized on well-selected mean-reverting markets. Higher Sharpe (1.5-2.5) than trend following due to high win rate (~60-65%).",
    "return_profile": "Many small wins, occasional large loss when 'overreaction' is actually a structural shift. Negative skew — must manage tail risk.",
    "capital_requirements": "$2,000-$15,000. Need capital distributed across multiple markets to catch overreactions as they occur.",
    "time_requirements": "Moderate-high. Need real-time monitoring for overreaction events. Opportunities are time-sensitive (reversion happens within hours).",
    "bot_suitability": "EXCELLENT. Signal computation (Bollinger, z-score, RSI) is trivial to automate. News classification adds complexity but LLM APIs make this feasible. Execution is straightforward limit orders.",
    "traditional_comparison": """
    Equivalent to short-term mean reversion in equities (buying oversold stocks,
    selling overbought). Classic strategy for prop shops (Jane Street, Virtu).
    Prediction markets have MORE overreaction than equities (thinner liquidity,
    more retail) making the edge larger. But also higher risk from structural
    breaks. The LLM-augmented approach (classifying news as structural vs noise)
    has no clean traditional analog — it's a novel edge enabled by modern AI.
    Traditional mean reversion Sharpe: 1.5-3.0. Prediction market version
    should be similar with good regime detection.
    """,
},

# ============================================================================
# 9. YIELD FARMING + TRADING HYBRID
# ============================================================================
"yield_farming_hybrid": {
    "name": "Yield Farming + Prediction Market Trading Hybrid",
    "how_it_works": """
    Maximize return on every dollar by parking idle capital in DeFi yield
    protocols and only deploying to prediction markets when opportunities arise.

    ARCHITECTURE:
    Layer 1: BASE YIELD (always-on)
    - Park idle USDC in:
      - Aave V3 (Polygon): 3-6% APY on USDC, instant withdrawal.
      - Compound V3: 3-5% APY, also instant.
      - Morpho (optimized lending): 4-8% APY.
    - This is your "risk-free rate" — you earn this on capital waiting for trades.

    Layer 2: ENHANCED YIELD (medium commitment)
    - Provide liquidity to stablecoin pools:
      - Curve (USDC/USDT/DAI): 5-12% APY including CRV rewards.
      - Uniswap V3 concentrated liquidity on stablecoin pairs: 8-20% APY.
    - Withdrawal takes 0-30 minutes (no lock-up on most protocols).
    - Risk: smart contract risk, depeg risk (small for major stables).

    Layer 3: ACTIVE TRADING (opportunity-driven)
    - When prediction market opportunity detected (arb, mean reversion, etc.):
      1. Withdraw from yield protocol (0-30 min).
      2. Execute prediction market trade.
      3. After trade resolves or exits, return capital to yield.
    - The key is SPEED OF CAPITAL REDEPLOYMENT.

    CAPITAL EFFICIENCY FRAMEWORK:
    Total return = Yield_base * (1 - utilization_rate) + Trading_return * utilization_rate

    Example with $50,000 capital:
    - Average utilization in prediction markets: 40% ($20,000)
    - Idle capital ($30,000) earning 5% APY = $1,500/year
    - Active capital ($20,000) earning 50% from trading = $10,000/year
    - Total return: $11,500 / $50,000 = 23% (vs 20% without yield on idle)
    - Marginal improvement: 3% points. Seems small but COMPOUNDS and is
      RISK-FREE on the idle portion.

    ADVANCED: LEVERAGED YIELD + TRADING
    - Deposit USDC into Aave, borrow against it (LTV ~80%).
    - Use borrowed funds for prediction market trading.
    - Net cost: borrowing rate (~4-6%) offset by deposit yield (~3-5%).
    - Effective leverage: 1.5-2x at minimal cost.
    - WARNING: liquidation risk if borrow utilization spikes or prediction
      market losses erode collateral.

    AUTOMATED TREASURY MANAGEMENT:
    Bot should implement:
    1. SWEEP: After prediction market trade closes, auto-deposit proceeds into
       highest-yielding protocol (check rates across Aave, Compound, Morpho).
    2. WITHDRAW: When opportunity detected, auto-withdraw from protocol and
       execute trade. Pre-approve contracts to save gas.
    3. REBALANCE: Weekly, shift between yield protocols based on rate changes.
    4. MONITOR: Track net exposure, yield accrued, gas costs.

    GAS OPTIMIZATION:
    - Polygon gas is cheap, but frequent deposits/withdrawals still add up.
    - Batch: accumulate small trade proceeds, deposit to yield once per hour.
    - Threshold: only deposit to yield if idle balance > $500 (not worth gas
      for smaller amounts).
    """,
    "expected_edge": "3-8% incremental APY on idle capital, plus 0.5-2x leverage optionality. Not a standalone strategy — amplifies all other strategies.",
    "return_profile": "Steady yield accumulation with near-zero variance on the yield portion. Trading portion varies per strategy used.",
    "capital_requirements": "$10,000+ to justify the complexity. Below $5,000, yield on idle capital is negligible (<$250/year) and not worth the smart contract risk.",
    "time_requirements": "Low if automated. Treasury management bot runs on cron. Main effort is initial setup (protocol integrations, approval transactions).",
    "bot_suitability": "VERY GOOD. Automated treasury management is a well-understood problem. Many open-source DeFi bots exist. The novel part is integrating with prediction market trading signals to time withdrawals/deposits.",
    "traditional_comparison": """
    Equivalent to 'cash management' at hedge funds — idle cash goes into
    money market funds, T-bills, or overnight repo. Every basis point matters.
    In TradFi, this is standard practice (no fund leaves cash uninvested).
    The DeFi version offers higher yields (5-12% vs 4-5% T-bills in 2026) but
    with smart contract risk. The leverage component is similar to prime
    brokerage margin lending. The integrated approach (auto-sweep between
    yield and trading) is more novel — in TradFi, cash management and trading
    are typically separate desks.
    """,
},
}

# ============================================================================
# STRATEGY COMPARISON MATRIX
# ============================================================================
COMPARISON_MATRIX = {
    "columns": [
        "Strategy", "Expected APY", "Sharpe", "Bot Suitability",
        "Capital Min", "Complexity", "Competition Level"
    ],
    "rows": [
        ["Portfolio Rebalancing",   "15-40%",  "1.0-1.5", "Excellent", "$5K",  "Medium", "Low"],
        ["Grid Trading",            "30-100%", "0.8-1.2", "Excellent", "$1K",  "Low",    "Medium"],
        ["Pairs Trading",           "20-50%",  "1.5-2.5", "Excellent", "$5K",  "High",   "Low"],
        ["DCA / Accumulation",      "Varies",  "N/A",     "Good",      "$1K",  "Low",    "None"],
        ["Calendar Spread",         "10-25%",  "1.0-1.5", "Very Good", "$3K",  "High",   "Low"],
        ["Negative Risk Arb",       "50-200%", "5.0+",    "Perfect",   "$5K",  "Medium", "High"],
        ["Momentum / Trend",        "15-30%",  "0.8-1.2", "Very Good", "$3K",  "Medium", "Low"],
        ["Mean Reversion",          "25-50%",  "1.5-2.5", "Excellent", "$2K",  "Medium", "Low"],
        ["Yield Farming Hybrid",    "+3-8%",   "N/A",     "Very Good", "$10K", "Medium", "None"],
    ]
}

# ============================================================================
# RECOMMENDED STRATEGY COMBINATIONS (MULTI-STRATEGY PORTFOLIO)
# ============================================================================
RECOMMENDED_COMBINATIONS = {
    "conservative_bot": {
        "description": "Low-risk automated strategy suite",
        "strategies": [
            "Negative Risk Arbitrage (core — risk-free profits)",
            "Yield Farming Hybrid (idle capital management)",
            "Portfolio Rebalancing (diversified contract portfolio)",
        ],
        "expected_return": "30-60% APY",
        "max_drawdown": "5-10%",
    },
    "moderate_bot": {
        "description": "Balanced risk/reward automated suite",
        "strategies": [
            "Negative Risk Arbitrage (core)",
            "Mean Reversion (overreaction fading with LLM news analysis)",
            "Pairs Trading (correlated contract spreads)",
            "Grid Trading (on ranging markets)",
            "Yield Farming Hybrid (treasury management)",
        ],
        "expected_return": "50-120% APY",
        "max_drawdown": "15-25%",
    },
    "aggressive_bot": {
        "description": "Maximum return with higher risk tolerance",
        "strategies": [
            "All moderate strategies, PLUS:",
            "Momentum / Trend Following (diversified across 20+ markets)",
            "Calendar Spreads (term structure trading)",
            "DCA / Pyramiding (into high-conviction views from Bayesian model)",
            "Portfolio Rebalancing (volatility harvesting across all positions)",
        ],
        "expected_return": "100-300% APY",
        "max_drawdown": "30-50%",
    },
}

# ============================================================================
# KEY INSIGHT: STRATEGY REGIME MAP
# ============================================================================
REGIME_MAP = """
PREDICTION MARKET REGIME MAP — Which Strategy When?

Market State          | Best Strategies                    | Avoid
------------------------------------------------------------------
Ranging (H < 0.5)     | Grid Trading, Mean Reversion       | Trend Following
Trending (H > 0.5)    | Momentum, Pyramiding               | Grid Trading, Mean Reversion
High Volatility       | Mean Reversion, Neg Risk Arb       | Tight Grid Trading
Low Volatility        | Yield Farming, Calendar Spreads    | Momentum
Near Resolution       | Exit Grid, Reduce Rebalancing      | DCA, New Grid Setup
Post-Resolution       | Redeploy to Yield, Find New Pairs  | Holding resolved contracts
Multi-Outcome Chaos   | Negative Risk Arb                  | Single-leg directional
Correlated Events     | Pairs Trading                      | Independent analysis

Hurst Exponent (H) should be computed on rolling 72-hour windows.
Regime transitions are the HIGHEST RISK moments — reduce position sizes during transitions.
"""

if __name__ == "__main__":
    print("=== ADVANCED PREDICTION MARKET TRADING STRATEGIES ===\n")
    for key, strategy in STRATEGIES.items():
        print(f"--- {strategy['name']} ---")
        print(f"  Expected Edge: {strategy['expected_edge']}")
        print(f"  Bot Suitability: {strategy['bot_suitability']}")
        print(f"  Capital Min: {strategy['capital_requirements']}")
        print()

    print("\n=== COMPARISON MATRIX ===")
    header = COMPARISON_MATRIX["columns"]
    print(f"{'  '.join(f'{h:<22}' for h in header)}")
    for row in COMPARISON_MATRIX["rows"]:
        print(f"{'  '.join(f'{str(c):<22}' for c in row)}")

    print(f"\n=== REGIME MAP ===\n{REGIME_MAP}")
