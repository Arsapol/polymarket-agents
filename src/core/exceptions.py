"""Custom exception hierarchy for the trading bot."""

from __future__ import annotations


class TradingBotError(Exception):
    """Base exception for all bot errors."""


class VenueConnectionError(TradingBotError):
    """Failed to connect or lost connection to a venue."""


class VenueAuthError(TradingBotError):
    """Authentication failed with a venue."""


class OrderRejectedError(TradingBotError):
    """Order was rejected by the venue."""

    def __init__(self, venue: str, reason: str) -> None:
        self.venue = venue
        self.reason = reason
        super().__init__(f"Order rejected by {venue}: {reason}")


class RiskLimitExceededError(TradingBotError):
    """Signal blocked by risk manager."""

    def __init__(self, reason: str) -> None:
        self.reason = reason
        super().__init__(f"Risk limit exceeded: {reason}")


class RateLimitError(TradingBotError):
    """API rate limit hit."""

    def __init__(self, venue: str, retry_after_ms: int = 0) -> None:
        self.venue = venue
        self.retry_after_ms = retry_after_ms
        super().__init__(f"Rate limit hit on {venue}, retry after {retry_after_ms}ms")


class InsufficientBalanceError(TradingBotError):
    """Not enough funds to place order."""

    def __init__(self, venue: str, required: str, available: str) -> None:
        self.venue = venue
        self.required = required
        self.available = available
        super().__init__(f"Insufficient balance on {venue}: need {required}, have {available}")
