# Polymarket Microstructure Analysis: 5-Minute Crypto Contract Arbitrage

**Compiled:** March 2026

> **TL;DR:** The $2,314/night claim via YES+NO micro-arbitrage on 5-min BTC/ETH contracts is almost certainly fabricated. The unified order book makes YES+NO < $1.00 structurally impossible to exploit, taker fees up to 3% eat all edge near 50/50 pricing, book depth on 5-min contracts is only $50-$500 at top-of-book, and API rate limits cap throughput. Realistic bot income via market making: $50-$300/night with significant variance, requiring $5,000-$20,000 in capital.

---

## 1. Order Book Reality

### Liquidity Depth on 5-Minute Crypto Contracts

| Metric | 5-Min Crypto | Political Markets (contrast) |
|---|---|---|
| Top-of-book size | $50-$500 | $10,000+ |
| Depth within 5 cents | $2,000-$5,000 per side | Much deeper |
| Meaningful price levels | 3-8 | Many more |
| Tick size | $0.01 | $0.01 |

### Why YES + NO < $1.00 Is an Illusion

On the unified CLOB, a YES buy at $0.60 **IS** a NO sell at $0.60. The matching engine pairs YES buyers with NO buyers when their prices sum to $1.00. There is no separate YES and NO book that can diverge.

**Why it *appears* below $1.00:**

1. Displayed prices are midpoints, not executable prices
2. Wide spreads make midpoints sum to < $1.00 even though executable asks sum to >= $1.00
3. Last trade prices shown when spread > $0.10 can be stale
4. Third-party aggregators with delayed data create illusions

**Worked example:**
```
YES ask = $0.55,  NO ask = $0.43
Total apparent cost = $0.98  (looks like $0.02 profit!)

But: $0.02 is the spread cost built into the book, not free money.
After ~3% taker fees on both legs: this is a LOSS.
```

### Book Shape and Volatility Behavior

**Normal conditions:** Market makers concentrate liquidity 1-3 ticks from midpoint. 5-min crypto books are sparsely quoted due to extreme inventory risk on expiring binaries.

**During FOMC/CPI/major moves:**
- Market makers pull quotes entirely from 5-min contracts
- Spreads blow out from 2-6 cents to 15-30+ cents
- Book becomes one-sided (everyone wants the same direction)
- Displayed prices lag reality most -- creating **false** arbitrage signals

---

## 2. Execution Challenges

### Timing Chain for a Two-Leg Trade

| Step | Latency |
|---|---|
| API round-trip to `clob.polymarket.com` | 50-200ms |
| Off-chain matching (once received) | <10ms |
| EIP-712 order signing (py-clob-client) | 5-20ms |
| **Total 2-leg execution (sequential)** | **150-500ms best case** |

**Context:** A $100 BTC move changes a 5-min binary's fair value by 5-20 cents. Your 150-500ms execution window is an eternity.

### Race Conditions

- Professional market makers: Builder Program access, higher rate limits, co-located infrastructure, <50ms reaction time
- The matching engine treats "YES buy at $0.60" and "NO buy at $0.40" as the **same order** -- there is no 2-leg arbitrage to execute
- MEV-style bots react in <50ms to book changes

### Partial Fill Risk

| Scenario | Result |
|---|---|
| Both legs fill | Hold YES + NO = $1.00 at resolution. Profit = $1.00 - cost |
| Only YES fills | **Directional binary position. Full outcome risk.** |
| Only NO fills | Same directional exposure, opposite direction |
| Neither fills | No risk, no profit. Wasted API calls. |

On 5-min expiries, a partial fill means **unintentional directional speculation on an expiring binary**. Mitigation: FOK (Fill-or-Kill) orders, but frequent rejections on thin books reduce throughput dramatically.

---

## 3. Market Impact

### Impact by Order Size (5-Min Crypto)

| Order Size | Impact |
|---|---|
| $100 | Minimal (1-2 ticks) |
| $500 | Moderate (3-5 ticks) |
| $1,000 | Severe (5-10+ ticks) |
| $5,000 | Likely walks through entire visible book |
| $10,000 | Unrealistic to fill on one side |

### Slippage Model: $500 Trade

```
Walking the book:
  Level 1: $200 @ $0.55  (0 ticks slippage)
  Level 2: $150 @ $0.56  (1 tick)
  Level 3: $100 @ $0.57  (2 ticks)
  Level 4:  $50 @ $0.58  (3 ticks)

  VWAP = $0.5620
  Slippage from mid = $0.022 (2.2 cents/share)

  Slippage cost on $500:  ~$20
  Taker fee on $500:      ~$15 (3%)
  ──────────────────────────────
  Total execution cost:   ~$35 (7% round-trip friction)
```

### The Urgency Tradeoff

5-min contracts expire, so urgency is extreme. You **cannot** use passive limit orders (they won't fill before expiry). You must cross the spread aggressively, which maximizes market impact. Counterparties demand wider spreads near expiry, compounding the problem.

---

## 4. Optimal Execution Strategy

### Order Type Comparison

| Type | Advantage | Disadvantage |
|---|---|---|
| Market / aggressive limit | Guaranteed fill | 3% taker fee + slippage |
| Resting limit | 0% maker fee + rebates | May not fill; adverse selection |
| Post-only limit | Guaranteed maker status | Rejected if it would cross; may never fill |

### Order Splitting (for $1,000+ trades)

1. Split into 3-5 child orders across price levels
2. Use GTD (Good-Til-Date) with expiry matching contract expiry
3. Stagger entry by 1-2 seconds to avoid telegraphing intent
4. Monitor WebSocket for book changes between child orders

### Queue Priority Model

Polymarket uses **price-time priority**:

1. Best price filled first
2. Same price: earliest order filled first
3. No size priority or pro-rata allocation
4. Post-only orders that would cross are rejected (not converted to taker)

**Implication:** Submit limit orders early and let them rest. Canceling and re-submitting loses time priority.

### Information Leakage

- All resting orders are visible to all participants
- Iceberg/hidden orders are **NOT** supported
- On-chain trading patterns (address, timing, size) are visible after settlement
- Large orders signal intent to every participant

---

## 5. Maker vs. Taker Decision

### Taker Fee Curve (Crypto Markets)

The fee is proportional to `min(price, 1 - price)` -- highest at 50/50, approaching zero at extremes:

| Price | Effective Taker Fee |
|---|---|
| $0.50 | ~3.0% |
| $0.40 / $0.60 | ~2.4% |
| $0.30 / $0.70 | ~1.8% |
| $0.20 / $0.80 | ~1.2% |
| $0.10 / $0.90 | ~0.6% |
| $0.05 / $0.95 | ~0.3% |

### Breakeven Analysis for YES+NO Pair (Taker)

```
Revenue per pair at resolution:  $1.00

Cost per pair:
  YES_ask + NO_ask + fee(YES_ask) + fee(NO_ask)

Example at 50/50:
  YES ask  = $0.52
  NO ask   = $0.52
  Fee(YES) = 3% * $0.52 = $0.0156
  Fee(NO)  = 3% * $0.48 = $0.0144
  ──────────────────────────────────
  Total    = $1.07
  Result   = $0.07 LOSS per pair
```

**Breakeven condition:** `YES_ask + NO_ask < $0.97` (combined spread > 3 cents). This only appears in extremely illiquid conditions where you cannot get both legs filled.

### Market Making Alternative

```
Strategy:
  Post YES bid at (fair_value - half_spread)
  Post NO  bid at ((1 - fair_value) - half_spread)
  Equivalently: YES ask at (fair_value + half_spread)

When both fill: collect spread on 0% fee + earn maker rebates
Risk: only one side fills → directional binary exposure
Required spread: 3-5 cents to cover adverse selection on 5-min crypto
```

---

## 6. Realistic Throughput

### API Constraints

| Tier | Rate Limit |
|---|---|
| Free | ~100 req/min (~1.7 req/sec) |
| Builder Program | ~200-500 req/min (estimated) |
| WebSocket | No rate limit on receiving (data only, not order submission) |

### Throughput Calculation

```
Requests per trade cycle:
  GET orderbook:        1
  POST order (YES):     1
  POST order (NO):      1
  GET order status x2:  2
  ─────────────────────
  Total:                5 requests

Max trade cycles/minute:  20
Realistic fill rate:      30-50%
Actual completed trades:  6-10 per minute
```

### Profit Scenarios

**Theoretical maximum (unrealistic assumptions):**
Continuous $0.02 edge, 100% fill rate, zero adverse selection, no competition, infinite depth at $100.

```
10 trades/min * $2.00 edge = $1,200/hour = $9,600/night
```

**Realistic estimate:**

```
2-3 trades/min * $0.25 edge = $30-$45/hour = $240-$360/night
```

Even this assumes consistent edge that would be competed away within days.

### Verdict on the $2,314/Night Claim

This would require **one of**:

1. ~$0.02 edge x ~1,200 trades/night at ~$100 each -- **impossible** given API limits and book depth
2. Large directional bets that happened to win -- **not arbitrage, just gambling**
3. **Fabrication** -- most likely explanation

---

## 7. Bot Design Recommendations

### Strategy 1: Passive Market Making (RECOMMENDED)

The only viable automated strategy on Polymarket crypto markets.

**Algorithm:**
1. Subscribe to WebSocket for real-time book updates
2. Compute fair value from external BTC/ETH spot prices (Binance, Coinbase feeds)
3. Post YES bid at `fair_value - half_spread`
4. Post NO bid at `(1 - fair_value) - half_spread` (equivalently YES ask at `fair_value + half_spread`)
5. Target spread: 3-5 cents (must exceed adverse selection cost)
6. Use POST-ONLY orders to guarantee maker status (0% fee)
7. Cancel and re-quote when spot price moves > 1 tick
8. Monitor inventory: if skewed, bias quotes to rebalance

**Parameters:**

| Parameter | Value |
|---|---|
| Half-spread | 1.5-2.5 cents (adjust for volatility) |
| Max inventory | $500-$1,000 per side per contract |
| Quote refresh rate | Every 2-5 seconds |
| Risk limit | Stop quoting if P&L drawdown > $50 per contract |

### Strategy 2: Informed Directional

**Requirement:** Faster BTC/ETH price feed than the average Polymarket participant.

1. Monitor BTC/ETH spot on multiple venues (Binance, Coinbase, Kraken)
2. When spot diverges from Polymarket implied probability by > spread + fees: buy YES or NO accordingly
3. Use FOK orders to avoid partial fills
4. Size: $50-$200 per trade (book depth constraint)

**Critical note:** If market makers use the same Binance feed, your edge is zero.

### Strategy 3: Cross-Market Arbitrage

Exploit price differences between Polymarket and Kalshi/dYdX perps/Derive options. Challenges include different settlement times, fee structures, capital locked across venues, and imperfect correlation.

### Unified Book Handling (Critical Implementation Detail)

```
Buying YES at $0.60  ==  Selling NO at $0.60  ==  Someone else buying NO at $0.40

ONE book, not two. The NO order book is the mirror of the YES book.

SDK methods:
  calculateMarketPrice()  →  Walk the book before every trade
  getOrderBook()          →  Returns bids (YES bids) and asks (YES asks = NO bids at complement)
```

---

## 8. Claim vs. Reality Summary

| Aspect | Claim Assumes | Reality |
|---|---|---|
| YES+NO < $1.00 | Frequent occurrence | Structurally impossible on unified book |
| Taker fees | Negligible | Up to 3% on crypto markets |
| Book depth | Deep enough for size | $50-$500 at top of book |
| Execution | Both legs fill atomically | Sequential API calls with race conditions |
| Competition | Bot is alone | Professional MMs with faster infrastructure |
| Throughput | Unlimited trades | ~100 req/min API limit |
| Edge persistence | Stable overnight | Competed away in minutes if real |

---

## Key Takeaways

1. **The viable play is market making with maker orders** (0% fee + rebates), not taker-side arbitrage. This is the single most important structural insight.

2. **YES+NO < $1.00 is an illusion** created by midpoint pricing on wide spreads. Executable prices always sum to >= $1.00, and taker fees push the cost even higher.

3. **Book depth is razor-thin** on 5-min contracts ($50-$500 at top). Any strategy requiring significant capital per trade is DOA.

4. **Execution is not atomic.** Two sequential API calls with 150-500ms latency mean the market can move between your legs. Partial fills leave you with unhedged directional exposure on expiring binaries.

5. **Realistic returns for a well-designed MM bot:** $50-$300/night with significant variance and drawdown risk, requiring $5,000-$20,000 in capital.

6. **The taker fee curve matters enormously.** At 50/50 pricing (where most 5-min crypto contracts trade), fees are ~3% per side. Any strategy paying taker fees at these levels needs extraordinary edge to break even.
