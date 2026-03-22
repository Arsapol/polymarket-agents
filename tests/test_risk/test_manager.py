"""Tests for the risk manager."""

from decimal import Decimal

from src.core.types import RiskLimits, Side, Signal
from src.risk.manager import RiskManager


def _make_limits(**overrides) -> RiskLimits:
    defaults = {
        "max_position_per_market": Decimal("500"),
        "max_total_exposure": Decimal("5000"),
        "max_daily_loss": Decimal("200"),
        "max_concentration_pct": 0.25,
        "max_open_orders": 20,
        "max_drawdown_pct": 0.10,
        "cooldown_after_loss_streak": 300,
    }
    return RiskLimits(**{**defaults, **overrides})


def _make_signal(**overrides) -> Signal:
    defaults = {
        "strategy_name": "test",
        "venue": "polymarket",
        "symbol": "BTC-5MIN-UP",
        "side": Side.BUY,
        "confidence": 0.8,
        "target_price": Decimal("0.60"),
        "size_suggestion": Decimal("100"),
        "reason": "test signal",
        "timestamp_ms": 1710000000000,
    }
    return Signal(**{**defaults, **overrides})


class TestRiskManager:
    def test_approve_signal_within_limits(self) -> None:
        rm = RiskManager(_make_limits())
        rm.set_equity(Decimal("10000"))
        approved, reason = rm.check_signal(_make_signal())
        assert approved is True
        assert reason == "approved"

    def test_block_after_daily_loss_limit(self) -> None:
        rm = RiskManager(_make_limits(max_daily_loss=Decimal("100")))
        rm.set_equity(Decimal("10000"))
        rm.update_pnl(Decimal("-150"))
        approved, reason = rm.check_signal(_make_signal())
        assert approved is False
        assert "Daily loss limit" in reason

    def test_block_exceeding_position_limit(self) -> None:
        rm = RiskManager(_make_limits(max_position_per_market=Decimal("50")))
        rm.set_equity(Decimal("10000"))
        signal = _make_signal(size_suggestion=Decimal("100"), target_price=Decimal("0.60"))
        approved, reason = rm.check_signal(signal)
        assert approved is False
        assert "Position limit" in reason

    def test_block_exceeding_total_exposure(self) -> None:
        rm = RiskManager(_make_limits(max_total_exposure=Decimal("50")))
        rm.set_equity(Decimal("10000"))
        signal = _make_signal(size_suggestion=Decimal("100"), target_price=Decimal("0.60"))
        approved, reason = rm.check_signal(signal)
        assert approved is False
        assert "Total exposure" in reason

    def test_reset_daily_clears_pnl(self) -> None:
        rm = RiskManager(_make_limits())
        rm.set_equity(Decimal("10000"))
        rm.update_pnl(Decimal("-150"))
        rm.reset_daily()
        approved, _ = rm.check_signal(_make_signal())
        assert approved is True
