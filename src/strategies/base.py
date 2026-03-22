"""Strategy abstract base class.

Strategies receive normalized ticks and emit signals.
They never interact with venues directly -- all execution goes through
the OrderRouter after passing through the RiskManager.
"""

from __future__ import annotations

from abc import ABC, abstractmethod

from src.core.types import NormalizedTick, OrderResult, Signal


class Strategy(ABC):
    """
    Base class for all trading strategies.

    Implementations:
        - CryptoLeadLagStrategy:    BTC drops on Binance -> sell YES on Polymarket
        - NegativeRiskArbStrategy:  Multi-outcome market sums to > $1 -> guaranteed profit
        - MarketMakingStrategy:     Post both sides, earn spread + maker rebates
        - InformationEdgeStrategy:  LLM-powered news analysis for event markets
    """

    @abstractmethod
    def name(self) -> str:
        """Unique strategy identifier."""

    @abstractmethod
    async def on_tick(self, tick: NormalizedTick) -> Signal | None:
        """
        Process a new tick. Return a Signal if there is a trading opportunity,
        or None if no action should be taken.
        """

    @abstractmethod
    async def on_fill(self, result: OrderResult) -> None:
        """Called when an order placed by this strategy is filled."""
