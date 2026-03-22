"""Venue adapter abstract base class.

Every exchange/prediction market implements this interface so the rest of the
system (strategies, risk, execution) is completely venue-agnostic.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from decimal import Decimal
from typing import AsyncIterator

from src.core.types import NormalizedTick, OrderRequest, OrderResult, Position


class VenueAdapter(ABC):
    """
    Abstract base for all venue integrations.

    Implementations:
        - PolymarketAdapter: py-clob-client, EIP-712 auth, WS market data
        - KalshiAdapter:     kalshi-python, JWT auth, WS market data
        - BinanceAdapter:    ccxt.pro, API key auth, WS market data
        - BybitAdapter:      ccxt.pro, API key auth, WS market data
    """

    @abstractmethod
    async def connect(self) -> None:
        """Establish connections (REST + WebSocket)."""

    @abstractmethod
    async def disconnect(self) -> None:
        """Gracefully close all connections."""

    @abstractmethod
    async def subscribe_market_data(self, symbols: list[str]) -> None:
        """Subscribe to real-time market data for given symbols."""

    @abstractmethod
    async def stream_ticks(self) -> AsyncIterator[NormalizedTick]:
        """Yield normalized ticks as they arrive from the venue."""

    @abstractmethod
    async def place_order(self, order: OrderRequest) -> OrderResult:
        """Submit an order to the venue. Returns fill information."""

    @abstractmethod
    async def cancel_order(self, order_id: str) -> bool:
        """Cancel an open order. Returns True if successfully cancelled."""

    @abstractmethod
    async def get_open_orders(self) -> list[OrderResult]:
        """Get all currently open orders on this venue."""

    @abstractmethod
    async def get_positions(self) -> list[Position]:
        """Get all current positions on this venue."""

    @abstractmethod
    async def get_balance(self) -> Decimal:
        """Get available balance (USDC/USD) on this venue."""

    @abstractmethod
    async def get_venue_name(self) -> str:
        """Return canonical venue name (e.g. 'polymarket', 'kalshi', 'binance')."""
