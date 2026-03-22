"""
Multi-Market Trading Bot Architecture
======================================

A unified trading system that operates across prediction markets (Polymarket, Kalshi)
and crypto exchanges (Binance, Bybit) with shared signal generation, per-venue execution,
and centralized risk management.

System Diagram:

                    +-------------------+
                    |   Monitoring &    |
                    |   Dashboard       |
                    +--------+----------+
                             |
+----------------------------+----------------------------+
|                    ORCHESTRATOR                          |
|  - Strategy lifecycle management                        |
|  - Config hot-reload                                    |
|  - Health checks & circuit breakers                     |
+---+----------+----------+----------+----------+---------+
    |          |          |          |          |
+---+---+ +---+---+ +----+----+ +---+---+ +---+----+
| Data  | |Signal | | Risk    | |Order  | | State  |
| Ingest| |Engine | | Manager | |Router | | Store  |
+---+---+ +---+---+ +----+----+ +---+---+ +---+----+
    |          |          |          |          |
+---+----------+----------+----------+----------+---------+
|                 VENUE ABSTRACTION LAYER                  |
+---+----------+----------+----------+----------+---------+
    |          |          |          |          |
+---+---+ +---+---+ +----+----+ +---+---+ +---+----+
|Poly-  | |Kalshi | |Binance  | |Bybit  | |Future  |
|market | |       | |Spot+Fut | |       | |Venues  |
+-------+ +-------+ +---------+ +-------+ +--------+


Tech Stack:
    Runtime:        Python 3.12+ with asyncio
    Polymarket:     py-clob-client (official)
    Kalshi:         kalshi-python (official)
    Crypto:         ccxt.pro (100+ exchanges, unified API, WebSocket)
    Data:           pandas, numpy, scipy
    Database MVP:   aiosqlite (SQLite, zero infrastructure)
    Database Prod:  asyncpg (PostgreSQL) + TimescaleDB
    Config:         pydantic-settings (typed config with env vars)
    Logging:        structlog (JSON structured logging)
    Monitoring:     prometheus-client + Grafana
    Testing:        pytest + pytest-asyncio
    Scheduling:     APScheduler
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass
from decimal import Decimal
from enum import Enum
from typing import AsyncIterator


# ---------------------------------------------------------------------------
# 1. CORE TYPES
# ---------------------------------------------------------------------------

class Side(Enum):
    BUY = "buy"
    SELL = "sell"


class OrderType(Enum):
    LIMIT = "limit"
    MARKET = "market"


class OrderStatus(Enum):
    PENDING = "pending"
    LIVE = "live"
    PARTIALLY_FILLED = "partially_filled"
    FILLED = "filled"
    CANCELLED = "cancelled"
    REJECTED = "rejected"


@dataclass(frozen=True)
class NormalizedTick:
    """Universal market data tick normalized across all venues."""
    venue: str
    symbol: str           # Normalized symbol e.g. "BTC-USD-5MIN-UP"
    bid: Decimal
    ask: Decimal
    mid: Decimal
    bid_size: Decimal
    ask_size: Decimal
    timestamp_ms: int


@dataclass(frozen=True)
class OrderRequest:
    """Venue-agnostic order request."""
    venue: str
    symbol: str
    side: Side
    order_type: OrderType
    price: Decimal
    size: Decimal
    time_in_force: str    # GTC, GTD, FOK, IOC


@dataclass(frozen=True)
class OrderResult:
    """Result of an order submission."""
    order_id: str
    venue: str
    status: OrderStatus
    filled_size: Decimal
    avg_fill_price: Decimal
    fees: Decimal
    timestamp_ms: int


@dataclass(frozen=True)
class Position:
    """Current position in a market."""
    venue: str
    symbol: str
    size: Decimal         # Positive = long, negative = short
    avg_entry: Decimal
    unrealized_pnl: Decimal
    realized_pnl: Decimal


@dataclass(frozen=True)
class Signal:
    """Trading signal emitted by a strategy."""
    strategy_name: str
    venue: str
    symbol: str
    side: Side
    confidence: float     # 0.0 to 1.0
    target_price: Decimal
    size_suggestion: Decimal
    reason: str
    timestamp_ms: int


@dataclass(frozen=True)
class RiskLimits:
    """Risk parameters for the unified risk manager."""
    max_position_per_market: Decimal     # e.g., $500
    max_total_exposure: Decimal          # e.g., $5000
    max_daily_loss: Decimal              # e.g., $200
    max_concentration_pct: float         # e.g., 0.25 (25% in one market)
    max_open_orders: int                 # e.g., 20
    max_drawdown_pct: float             # e.g., 0.10 (10% halt threshold)
    cooldown_after_loss_streak: int     # seconds to pause after N losses


# ---------------------------------------------------------------------------
# 2. VENUE ABSTRACTION LAYER
# ---------------------------------------------------------------------------

class VenueAdapter(ABC):
    """
    Every venue implements this interface. This is the key architectural
    abstraction that allows ONE system to trade across multiple markets.

    Venue-Specific Adapters:
        Polymarket:  py-clob-client, EIP-712 -> HMAC L2 auth
                     WS: wss://ws-subscriptions-clob.polymarket.com/ws/market
                     Zero maker fees, gasless trading on Polygon
        Kalshi:      kalshi-python, email/password -> JWT or API key
                     WS: wss://trading-api.kalshi.com/trade-api/ws/v2
                     CFTC regulated, USD fiat
        Binance:     ccxt.pro, API key + secret
                     WS: wss://stream.binance.com:9443/ws
                     Highest liquidity, futures available
        Bybit:       ccxt.pro, API key + secret
                     WS: wss://stream.bybit.com/v5/public/spot
                     Good API, testnet available
    """

    @abstractmethod
    async def connect(self) -> None: ...

    @abstractmethod
    async def disconnect(self) -> None: ...

    @abstractmethod
    async def subscribe_market_data(self, symbols: list[str]) -> None: ...

    @abstractmethod
    async def stream_ticks(self) -> AsyncIterator[NormalizedTick]: ...

    @abstractmethod
    async def place_order(self, order: OrderRequest) -> OrderResult: ...

    @abstractmethod
    async def cancel_order(self, order_id: str) -> bool: ...

    @abstractmethod
    async def get_open_orders(self) -> list[OrderResult]: ...

    @abstractmethod
    async def get_positions(self) -> list[Position]: ...

    @abstractmethod
    async def get_balance(self) -> Decimal: ...

    @abstractmethod
    async def get_venue_name(self) -> str: ...


# ---------------------------------------------------------------------------
# 3. STRATEGY BASE CLASS
# ---------------------------------------------------------------------------

class Strategy(ABC):
    """
    Base class for all trading strategies.

    Strategies receive normalized ticks and emit signals.
    They never interact with venues directly.

    Example strategies:
        1. CryptoLeadLag:     BTC drops on Binance -> sell YES on Polymarket
        2. NegativeRiskArb:   Multi-outcome market sums to > $1 -> guaranteed profit
        3. MarketMaking:      Post both sides, earn spread + maker rebates
        4. InformationEdge:   LLM-powered news analysis for event markets
    """

    @abstractmethod
    def name(self) -> str: ...

    @abstractmethod
    async def on_tick(self, tick: NormalizedTick) -> Signal | None: ...

    @abstractmethod
    async def on_fill(self, result: OrderResult) -> None: ...


# ---------------------------------------------------------------------------
# 4. SYMBOL NORMALIZATION
# ---------------------------------------------------------------------------

SYMBOL_MAP: dict[str, dict[str, str]] = {
    "polymarket": {
        # token_id -> normalized symbol
        # Populated dynamically from Gamma API on startup
    },
    "kalshi": {
        # kalshi ticker -> normalized symbol
    },
    "binance": {
        "BTCUSDT": "BN:BTC-USD-SPOT",
        "ETHUSDT": "BN:ETH-USD-SPOT",
        "SOLUSDT": "BN:SOL-USD-SPOT",
    },
    "bybit": {
        "BTCUSDT": "BB:BTC-USD-SPOT",
        "ETHUSDT": "BB:ETH-USD-SPOT",
    },
}


# ---------------------------------------------------------------------------
# 5. API ENDPOINTS REFERENCE
# ---------------------------------------------------------------------------

VENUE_ENDPOINTS: dict[str, dict[str, str]] = {
    "polymarket_clob": {
        "rest": "https://clob.polymarket.com",
        "ws_market": "wss://ws-subscriptions-clob.polymarket.com/ws/market",
        "ws_user": "wss://ws-subscriptions-clob.polymarket.com/ws/user",
        "docs": "https://docs.polymarket.com",
    },
    "polymarket_gamma": {
        "rest": "https://gamma-api.polymarket.com",
        "docs": "https://docs.polymarket.com",
    },
    "kalshi": {
        "rest": "https://trading-api.kalshi.com/trade-api/v2",
        "ws": "wss://trading-api.kalshi.com/trade-api/ws/v2",
        "docs": "https://trading-api.readme.io",
    },
    "binance_spot": {
        "rest": "https://api.binance.com/api/v3",
        "ws": "wss://stream.binance.com:9443/ws",
        "docs": "https://binance-docs.github.io",
    },
    "binance_futures": {
        "rest": "https://fapi.binance.com/fapi/v1",
        "ws": "wss://fstream.binance.com/ws",
        "docs": "https://binance-docs.github.io",
    },
    "bybit": {
        "rest": "https://api.bybit.com/v5",
        "ws": "wss://stream.bybit.com/v5/public",
        "docs": "https://bybit-exchange.github.io",
    },
}


# ---------------------------------------------------------------------------
# 6. FEE MODELS PER VENUE
# ---------------------------------------------------------------------------

FEE_SCHEDULE: dict[str, dict[str, Decimal]] = {
    "polymarket_standard":  {"maker": Decimal("0"),       "taker": Decimal("0")},
    "polymarket_crypto":    {"maker": Decimal("0"),       "taker": Decimal("0.03")},     # 15-min crypto, up to 3%
    "polymarket_sports":    {"maker": Decimal("0"),       "taker": Decimal("0.0156")},   # Max 1.56% at 50%
    "polymarket_us_dcm":    {"maker": Decimal("-0.001"),  "taker": Decimal("0.001")},    # 0.1% taker, 0.1% rebate
    "kalshi":               {"maker": Decimal("-0.002"),  "taker": Decimal("0.007")},    # ~0.7% avg, 0.2% rebate
    "binance_spot":         {"maker": Decimal("0.001"),   "taker": Decimal("0.001")},    # 0.1% / 0.1%
    "binance_futures":      {"maker": Decimal("0.0002"),  "taker": Decimal("0.0005")},   # 0.02% / 0.05%
    "bybit_spot":           {"maker": Decimal("0.001"),   "taker": Decimal("0.001")},
}


# ---------------------------------------------------------------------------
# 7. INFRASTRUCTURE COST TIERS
# ---------------------------------------------------------------------------

INFRA_COSTS = {
    "stage_1_mvp": {
        "monthly_total": "$12-30",
        "components": {
            "vps_2vcpu_4gb": "$12-24 (DigitalOcean/Hetzner/Vultr US East)",
            "database_sqlite": "$0 (on-disk, same VPS)",
            "monitoring_grafana_free": "$0 (50GB/month free tier)",
            "alerting_discord_telegram": "$0 (webhooks)",
            "crypto_data_binance_ws": "$0 (free)",
            "prediction_market_apis": "$0 (free)",
        },
    },
    "stage_2_proven": {
        "monthly_total": "$50-150",
        "components": {
            "vps_4vcpu_8gb": "$24-48",
            "managed_postgresql": "$15-25 (TimescaleDB for tick data)",
            "news_api": "$0-50",
            "backup_vps": "$12-24 (hot standby)",
        },
    },
    "stage_3_production": {
        "monthly_total": "$150-400",
        "components": {
            "primary_vps_8vcpu_16gb": "$48-96",
            "failover_vps": "$24-48 (different AZ)",
            "managed_timescaledb": "$25-50",
            "news_sentiment_apis": "$50-200",
            "alerting_pagerduty": "$0-20",
        },
    },
    "break_even": {
        "stage_1": "Need > $30/mo profit. Achievable with $2k+ capital.",
        "stage_2": "Need > $150/mo profit. Requires $5k+ capital and proven edge.",
        "stage_3": "Need > $400/mo profit. Requires $10k+ capital, multiple strategies.",
    },
}


# ---------------------------------------------------------------------------
# 8. ROADMAP
# ---------------------------------------------------------------------------

ROADMAP = {
    "week_1_2_foundation": {
        "goal": "Can you place an order and get filled?",
        "day_1_2": [
            "Project setup: Python 3.12, uv, project structure",
            "Polymarket wallet setup, fund with $100 USDC.e",
            "Test: place and cancel a single order via py-clob-client",
        ],
        "day_3_5": [
            "WebSocket connection to Polymarket market channel",
            "Subscribe to 3-5 crypto markets, log ticks to SQLite",
            "Auto-reconnect logic with exponential backoff",
        ],
        "day_6_8": [
            "Binance WebSocket for BTC/ETH spot price",
            "Simple threshold signal: BTC dropped 1.5% in 60s",
            "Paper trade: log signals without executing",
        ],
        "day_9_10": [
            "Wire signal -> risk check -> order execution",
            "Conservative limits: $50/market, $200 total",
            "Telegram/Discord alerts on every trade",
        ],
    },
    "week_3_4_robustness": {
        "goal": "Can it run 24/7 without losing money to bugs?",
        "tasks": [
            "Crash recovery (reconcile positions on restart)",
            "Partial fill handling",
            "Rate limit management (token bucket)",
            "Circuit breaker on consecutive failures",
            "Add second venue (Kalshi) using same VenueAdapter interface",
            "Prometheus metrics + Grafana dashboard",
            "Deploy to VPS (DigitalOcean US East, $12-24/mo, systemd)",
        ],
    },
    "month_2_3_production": {
        "goal": "Can it make money consistently?",
        "tasks": [
            "Backtesting framework with historical data",
            "Information edge strategy (LLM-powered news trading)",
            "Market making strategy",
            "Migrate SQLite -> PostgreSQL + TimescaleDB",
            "Multi-strategy orchestration",
            "Builder Program application to Polymarket",
            "Cross-venue arbitrage (Polymarket vs Kalshi)",
        ],
    },
    "defer_indefinitely": [
        "Machine learning models (rule-based signals first)",
        "Custom web dashboard (Grafana is fine)",
        "Kubernetes/Docker orchestration (systemd is fine)",
        "Multi-account management",
        "Social trading features",
        "Mobile app",
    ],
}


# ---------------------------------------------------------------------------
# 9. SQLITE SCHEMA (MVP)
# ---------------------------------------------------------------------------

SQLITE_SCHEMA = """
-- Trades log
CREATE TABLE IF NOT EXISTS trades (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    order_id TEXT NOT NULL,
    venue TEXT NOT NULL,
    symbol TEXT NOT NULL,
    side TEXT NOT NULL,
    price REAL NOT NULL,
    size REAL NOT NULL,
    fees REAL NOT NULL,
    strategy TEXT NOT NULL,
    signal_confidence REAL,
    timestamp_ms INTEGER NOT NULL,
    created_at DATETIME DEFAULT CURRENT_TIMESTAMP
);

-- Positions (current state)
CREATE TABLE IF NOT EXISTS positions (
    venue TEXT NOT NULL,
    symbol TEXT NOT NULL,
    size REAL NOT NULL DEFAULT 0,
    avg_entry REAL NOT NULL DEFAULT 0,
    realized_pnl REAL NOT NULL DEFAULT 0,
    updated_at DATETIME DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (venue, symbol)
);

-- Tick data (for backtesting)
CREATE TABLE IF NOT EXISTS ticks (
    venue TEXT NOT NULL,
    symbol TEXT NOT NULL,
    bid REAL NOT NULL,
    ask REAL NOT NULL,
    bid_size REAL,
    ask_size REAL,
    timestamp_ms INTEGER NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_ticks_symbol_ts ON ticks(venue, symbol, timestamp_ms);

-- Strategy performance
CREATE TABLE IF NOT EXISTS strategy_metrics (
    strategy TEXT NOT NULL,
    date TEXT NOT NULL,
    trades INTEGER DEFAULT 0,
    wins INTEGER DEFAULT 0,
    losses INTEGER DEFAULT 0,
    gross_pnl REAL DEFAULT 0,
    fees_paid REAL DEFAULT 0,
    net_pnl REAL DEFAULT 0,
    max_drawdown REAL DEFAULT 0,
    PRIMARY KEY (strategy, date)
);

-- Bot state (for crash recovery)
CREATE TABLE IF NOT EXISTS bot_state (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL,
    updated_at DATETIME DEFAULT CURRENT_TIMESTAMP
);
"""


# ---------------------------------------------------------------------------
# 10. DEPENDENCIES (for pyproject.toml)
# ---------------------------------------------------------------------------

DEPENDENCIES = [
    # Venue clients
    "py-clob-client>=0.15.0",       # Polymarket CLOB
    "kalshi-python>=0.5.0",          # Kalshi exchange
    "ccxt>=4.0.0",                   # Binance, Bybit, 100+ exchanges

    # Async
    "aiohttp>=3.9.0",
    "websockets>=12.0",
    "aiosqlite>=0.19.0",

    # Data
    "pandas>=2.2.0",
    "numpy>=1.26.0",
    "scipy>=1.12.0",

    # Config & validation
    "pydantic>=2.6.0",
    "pydantic-settings>=2.2.0",
    "pyyaml>=6.0.0",

    # Crypto
    "eth-account>=0.11.0",          # Ethereum signing
    "web3>=6.0.0",                   # Web3 utilities

    # Monitoring
    "structlog>=24.1.0",
    "prometheus-client>=0.20.0",

    # Scheduling
    "apscheduler>=3.10.0",
]

DEV_DEPENDENCIES = [
    "pytest>=8.0.0",
    "pytest-asyncio>=0.23.0",
    "pytest-cov>=4.1.0",
    "ruff>=0.3.0",
]

BACKTEST_DEPENDENCIES = [
    "matplotlib>=3.8.0",
    "seaborn>=0.13.0",
]


# ---------------------------------------------------------------------------
# 11. PROJECT STRUCTURE
# ---------------------------------------------------------------------------

PROJECT_STRUCTURE = """
polymarket-agents/
|-- pyproject.toml
|-- .env.example
|-- config/
|   |-- settings.py          # Pydantic settings with env vars
|   +-- venues.yaml          # Venue-specific configuration
|-- src/
|   |-- __init__.py
|   |-- main.py              # Entry point, orchestrator
|   |-- core/
|   |   |-- __init__.py
|   |   |-- types.py         # NormalizedTick, Signal, Order, Position
|   |   |-- event_bus.py     # asyncio pub/sub
|   |   +-- exceptions.py    # Custom exceptions
|   |-- venues/
|   |   |-- __init__.py
|   |   |-- base.py          # VenueAdapter ABC
|   |   |-- polymarket.py    # Polymarket adapter
|   |   |-- kalshi.py        # Kalshi adapter
|   |   |-- binance.py       # Binance adapter (data feed)
|   |   +-- symbols.py       # Symbol normalization
|   |-- strategies/
|   |   |-- __init__.py
|   |   |-- base.py          # Strategy ABC
|   |   |-- crypto_lead_lag.py
|   |   |-- negative_risk_arb.py
|   |   |-- market_making.py
|   |   +-- info_edge.py
|   |-- risk/
|   |   |-- __init__.py
|   |   |-- manager.py       # RiskManager
|   |   |-- limits.py        # RiskLimits config
|   |   +-- sizing.py        # Kelly criterion, position sizing
|   |-- execution/
|   |   |-- __init__.py
|   |   |-- router.py        # OrderRouter
|   |   +-- rate_limiter.py  # Token bucket rate limiter
|   |-- data/
|   |   |-- __init__.py
|   |   |-- store.py         # SQLite/Postgres abstraction
|   |   |-- migrations.py    # Schema migrations
|   |   +-- models.py        # DB models
|   |-- monitoring/
|   |   |-- __init__.py
|   |   |-- metrics.py       # Prometheus metrics
|   |   |-- alerts.py        # AlertManager
|   |   +-- dashboard.py     # Simple HTTP status endpoint
|   +-- backtest/
|       |-- __init__.py
|       |-- engine.py        # BacktestEngine
|       |-- fee_model.py     # Per-venue fee simulation
|       |-- slippage_model.py
|       +-- data_loader.py   # Load historical ticks
|-- tests/
|   |-- __init__.py
|   |-- test_venues/
|   |-- test_strategies/
|   |-- test_risk/
|   +-- test_backtest/
|-- scripts/
|   |-- setup_wallet.py      # One-time Polymarket wallet setup
|   |-- test_connectivity.py # Verify all venue connections
|   +-- collect_data.py      # Historical data collection
+-- research/                 # Existing research files
"""


# ---------------------------------------------------------------------------
# 12. MONITORING & ALERTING
# ---------------------------------------------------------------------------

PROMETHEUS_METRICS = {
    "signals_total": "Counter - Signals generated [strategy, venue]",
    "orders_total": "Counter - Orders placed [venue, side, status]",
    "order_latency_ms": "Histogram - Order submission latency [venue]",
    "fill_rate": "Gauge - Order fill rate [venue]",
    "total_exposure_usd": "Gauge - Total position exposure",
    "daily_pnl_usd": "Gauge - Daily P&L",
    "drawdown_pct": "Gauge - Current drawdown from peak",
    "ws_connected": "Gauge - WebSocket connection status [venue]",
    "rate_limit_remaining": "Gauge - API rate limit headroom [venue]",
    "tick_lag_ms": "Histogram - Tick processing lag [venue]",
}

ALERT_RULES = {
    "ws_disconnected":    {"condition": "Any venue WS down > 30s",      "action": "Telegram notification"},
    "daily_loss_limit":   {"condition": "PnL < -$200",                  "action": "Halt trading, alert"},
    "high_latency":       {"condition": "Order latency > 500ms",        "action": "Warning, check network"},
    "rate_limit_close":   {"condition": "< 20% headroom",               "action": "Reduce order frequency"},
    "position_stuck":     {"condition": "Open position > 4 hours",      "action": "Review and alert"},
    "bot_crash":          {"condition": "Health check fails",           "action": "Auto-restart + alert"},
}


# ---------------------------------------------------------------------------
# 13. BACKTESTING REFERENCE
# ---------------------------------------------------------------------------

BACKTEST_DATA_SOURCES = {
    "polymarket_subgraph": {"data": "Historical trades, resolution", "cost": "Free", "quality": "Good, no orderbook depth"},
    "polymarket_rest":     {"data": "Periodic orderbook snapshots",  "cost": "Free (rate limited)", "quality": "Must collect yourself"},
    "binance_historical":  {"data": "Klines, trades, orderbook",    "cost": "Free (API)", "quality": "Excellent"},
    "coingecko":           {"data": "Daily OHLCV",                  "cost": "Free", "quality": "Good for daily signals"},
    "kalshi_api":          {"data": "Historical trades",            "cost": "Free (with account)", "quality": "Limited depth"},
}

BACKTEST_CHECKLIST = [
    "Realistic fee model per venue",
    "Slippage model based on order size vs book depth",
    "No look-ahead bias (use only data available at signal time)",
    "Account for latency (add 100-200ms delay to signal execution)",
    "Track max drawdown, Sharpe ratio, win rate, profit factor",
    "Out-of-sample testing (train on 70%, test on 30%)",
    "Walk-forward optimization (rolling train/test windows)",
]


# ---------------------------------------------------------------------------
# 14. PRIORITY BUILD ORDER
# ---------------------------------------------------------------------------

BUILD_PRIORITY = [
    "1. Polymarket adapter (you already have research on this)",
    "2. Binance data feed (free, high-quality crypto prices)",
    "3. One strategy (crypto lead-lag is simplest to validate)",
    "4. Risk manager (protect capital from bugs)",
    "5. SQLite state store (survive restarts)",
    "6. Monitoring (know what your bot is doing)",
    "7. Kalshi adapter (second venue for cross-market opportunities)",
    "8. Backtesting (validate before scaling capital)",
]


# ---------------------------------------------------------------------------
# SUMMARY
# ---------------------------------------------------------------------------

"""
This architecture gives you:
- ONE system that trades across 4+ venues with a unified interface
- Pluggable strategies that can be added/removed without touching infrastructure
- Centralized risk that prevents any single strategy from blowing up your account
- MVP in 2 weeks with a single venue and one strategy
- Production in 3 months with multiple venues, strategies, and full monitoring
- Infrastructure cost starting at $12/month, scaling only when profitable

The hardest part is NOT the engineering. It's finding a sustainable edge.
Build the system fast, then spend 80% of your time on strategy research and backtesting.

WHY PYTHON (not Rust/TypeScript):
- Rust: 5-10x slower to develop. Latency difference (50ms vs 5ms) irrelevant when
  network RTT is 20-80ms. Only matters for HFT/co-located systems.
- TypeScript: Polymarket TS client exists, but Python has vastly better data science ecosystem.
- Hybrid (later): If a hot path becomes a bottleneck, write a Rust extension via PyO3.
  This is a month-3+ optimization.
"""
