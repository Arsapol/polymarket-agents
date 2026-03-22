"""Core domain types shared across all modules. All types are immutable (frozen dataclasses)."""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
from enum import Enum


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
    symbol: str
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
    time_in_force: str  # GTC, GTD, FOK, IOC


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
    size: Decimal  # Positive = long, negative = short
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
    confidence: float  # 0.0 to 1.0
    target_price: Decimal
    size_suggestion: Decimal
    reason: str
    timestamp_ms: int


@dataclass(frozen=True)
class RiskLimits:
    """Risk parameters for the unified risk manager."""

    max_position_per_market: Decimal
    max_total_exposure: Decimal
    max_daily_loss: Decimal
    max_concentration_pct: float
    max_open_orders: int
    max_drawdown_pct: float
    cooldown_after_loss_streak: int  # seconds
