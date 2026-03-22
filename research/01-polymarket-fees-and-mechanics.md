# Polymarket Fees & Trading Mechanics

**Compiled: March 2026**

## TL;DR

Polymarket charges **zero fees on standard markets** but has introduced taker fees on 15-minute crypto (up to 3%) and select sports markets (up to 1.56%). Maker orders remain free across all markets. The platform uses a hybrid-decentralized CLOB (off-chain matching, on-chain settlement on Polygon). Actual trading cost = explicit fees + bid-ask spread -- a zero-fee market with a wide spread can cost more than a fee-bearing market with tight quotes.

---

## 1. Trading Fee Structure

### Global Platform (Non-US)

| Market Type | Maker Fee | Taker Fee | Notes |
|---|---|---|---|
| Standard markets | 0% | 0% | Most markets as of March 2026 |
| 15-min crypto (BTC, ETH, SOL, XRP) | 0% | Up to 3% | Variable by trade params and probability range |
| Sports (NCAAB, Serie A) | 0% (+ 25% rebate on taker fees) | Up to 1.56% | Max at 50% probability, decreasing toward extremes |

### US Regulated Exchange (CFTC DCM)

| Fee Type | Rate |
|---|---|
| Taker fee | 0.10% (10 bps) on Total Contract Premium |
| Maker rebate | 0.10% (10 bps) on Total Contract Premium |
| Deposit/Withdrawal | Free |

### Fee Timeline

| Date | Change |
|---|---|
| 2024-2025 | No fees; Polymarket subsidized liquidity via maker incentives |
| November 2025 | US DCM launched: 0.10% taker fee, 0.10% maker rebate |
| January 2026 | Taker fees on 15-min crypto markets (up to 3%) |
| February 2026 | Taker fees piloted on NCAAB and Serie A sports markets |

### Revenue

- Weekly fee revenue exceeded **$1.08M** by February 2026
- 15-min crypto markets alone generated **$787K** in one week (January 2026)

---

## 2. Spread Costs (The Hidden Fee)

Polymarket displays the **midpoint** of the bid-ask spread. If the spread exceeds $0.10, the last traded price is shown instead.

**Example:**

```
Bid: $0.34 / Ask: $0.40
Spread: $0.06 (6 cents)
Displayed probability: 37%
```

**The critical insight:**

> A 0% fee market with a 5-cent spread costs more than a 2% fee market with penny-wide quotes.
>
> **Actual cost = explicit fees + spread**

Spreads are tighter in high-volume markets (US elections, major crypto) and wider in niche/low-liquidity markets.

---

## 3. Settlement

- **Fee:** None. Zero settlement fees on winning positions.
- **Winning shares** settle at **$1.00 USDC** each
- **Losing shares** settle at **$0.00**
- **Resolution:** UMA oracle system with bond-based proposal mechanism
  1. Proposer posts a USDC.e bond
  2. If verified correct: bond returned + reward
  3. If incorrect: bond forfeited

---

## 4. Withdrawal & Gas Fees

| Component | Cost |
|---|---|
| Polymarket deposit/withdrawal | Free |
| Polygon gas | ~$0.02-$0.05 |
| Ethereum gas | Standard ETH gas (higher, variable) |
| Coinbase on/off ramp | Often near zero |
| MoonPay on/off ramp | 1-2% processing fee |

Some withdrawal delays have been reported during Ethereum network congestion.

---

## 5. How Polymarket Works

### Core Mechanics

- **Market type:** Binary outcome markets (YES/NO questions)
- **Share pricing:** YES and NO shares priced between $0.00 and $1.00
- **Complementary pricing:** `YES + NO = $1.00` always (fully collateralized by USDC)
- **Probability interpretation:** Share price = market-implied probability (e.g., YES at $0.37 = 37%)

### CLOB Order Book Architecture

```
+------------------+      +-------------------+
| Off-Chain Layer  |      | On-Chain Layer    |
|                  |      | (Polygon)         |
| Order matching   | ---> | Position          |
| Quoting          |      | settlement via    |
| Low latency      |      | smart contracts   |
+------------------+      +-------------------+
```

- **Limit orders** (maker): Sit on the book, always 0% fee
- **Market orders** (taker): Instant fill, fee may apply
- **Unified book:** A YES buy at $0.60 matches against a NO buy at $0.40 (prices sum to $1.00); the operator creates new outcome tokens from collateral

### Resolution Process

1. Outcome is proposed with a USDC.e bond
2. UMA oracle reviews and verifies the proposal
3. If approved: winning shares pay $1.00, losing shares worth $0.00
4. Bond returned to proposer (+ reward) if correct; forfeited if incorrect

---

## 6. API Access

### Available APIs

| API | Purpose |
|---|---|
| CLOB API | Order placement, cancellation, trading |
| Gamma Markets API | Market data, metadata, pricing |
| Core API | User data, positions, trades |

### Rate Limits

| Tier | Limit |
|---|---|
| Free tier | ~100 requests/minute (~1,000 calls/hour) |
| Trading endpoints | Both burst limits (short spikes) and sustained limits |
| Market makers (Builder Program) | Higher limits |

- Enforcement via Cloudflare throttling (requests queued, not rejected)
- Sliding time windows for reset
- Tiered system documented at `docs.polymarket.com/builders/tiers`

### Client Libraries

- Official Python client: `py-clob-client`
- Official TypeScript client
- WebSocket support for real-time data

---

## 7. Platform Comparison

| Feature | Polymarket (Global) | Polymarket (US DCM) | Kalshi |
|---|---|---|---|
| Maker fees | 0% | 0% (+ 0.10% rebate) | 0% (+ 0.2-0.3% rebate) |
| Taker fees | 0% standard; up to 3% crypto; up to 1.56% sports | 0.10% | ~0.6-1.75% variable |
| Settlement fee | None | None | None |
| Deposits/Withdrawals | Free (+ gas) | Free | Free |
| Currency | USDC (crypto) | USDC | USD (fiat) |
| Regulation | CFTC DCM (US entity) | CFTC DCM | CFTC DCM |
| 2025 Volume | $33.4B | -- | $43.1B |

**Kalshi taker fee formula:**

```
fee = ceil(0.07 * contracts * price * (1 - price))
```

**Metaculus** is a forecasting platform (no monetary payouts, no fees). Better for long-term technical questions where domain expertise matters.

---

## Key Takeaways

1. **Makers trade free everywhere.** If you can use limit orders, Polymarket is the cheapest prediction market by a wide margin.
2. **15-min crypto fees are steep.** Up to 3% taker fee creates a significant hurdle for short-term strategies.
3. **Spread matters more than fees.** Always check the order book depth before trading. A zero-fee market with a 5c spread costs more than a 2% fee market with penny quotes.
4. **For trades priced 30c-70c, Polymarket is generally cheaper than Kalshi.** Kalshi's formula penalizes mid-probability trades.
5. **The platform is in a revenue generation phase.** Expect fees to expand to more market types over time.
6. **API rate limits are the bottleneck for bots.** Free tier caps at ~100 req/min. Aggressive strategies need the Builder Program.
7. **Competitors are entering.** Robinhood and Coinbase are launching prediction markets -- fee structures TBD.
