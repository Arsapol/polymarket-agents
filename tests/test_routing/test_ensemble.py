"""Tests for EnsembleWeighter."""

from __future__ import annotations

from decimal import Decimal
from unittest.mock import MagicMock

import pytest

from src.routing.ensemble import (
    EnsembleWeighter,
    CONFLICT_DOMINANCE_THRESHOLD,
    DEDUP_WINDOW_MS,
    MIN_ENSEMBLE_CONFIDENCE,
)
from src.core.types import (
    MarketCategory,
    MarketRegime,
    NormalizedTick,
    Side,
    Signal,
)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _make_router(win_rate: float = 0.6) -> MagicMock:
    """Return a minimal ModelRouter mock where all strategies share one win_rate."""
    perf = MagicMock()
    perf.win_rate = win_rate
    router = MagicMock()
    # _weight() calls router.get_performance(signal.strategy_name)
    router.get_performance.return_value = perf
    return router


def _make_tick(symbol: str = "BTC-YES", timestamp_ms: int = 1_000_000) -> NormalizedTick:
    return NormalizedTick(
        venue="polymarket",
        symbol=symbol,
        bid=Decimal("0.49"),
        ask=Decimal("0.51"),
        mid=Decimal("0.50"),
        bid_size=Decimal("1000"),
        ask_size=Decimal("1000"),
        timestamp_ms=timestamp_ms,
    )


def _make_signal(
    side: Side = Side.BUY,
    confidence: float = 0.70,
    symbol: str = "BTC-YES",
    strategy_name: str = "strategy_a",
    model_uncertainty: float = 0.1,
    timestamp_ms: int = 1_000_000,
) -> Signal:
    return Signal(
        strategy_name=strategy_name,
        venue="polymarket",
        symbol=symbol,
        side=side,
        confidence=confidence,
        target_price=Decimal("0.55"),
        size_suggestion=Decimal("100"),
        reason="test",
        timestamp_ms=timestamp_ms,
        model_uncertainty=model_uncertainty,
    )


# ---------------------------------------------------------------------------
# All-agree BUY
# ---------------------------------------------------------------------------

class TestAllAgree:
    def test_all_buy_returns_buy_signal(self):
        router = _make_router(win_rate=0.6)
        weighter = EnsembleWeighter(router)
        tick = _make_tick()
        signals = [
            _make_signal(side=Side.BUY, confidence=0.70, strategy_name="a"),
            _make_signal(side=Side.BUY, confidence=0.80, strategy_name="b"),
        ]
        result = weighter.blend(tick, signals)
        assert result is not None
        assert result.side == Side.BUY

    def test_all_buy_blended_confidence_is_weighted_average(self):
        router = _make_router(win_rate=0.6)
        weighter = EnsembleWeighter(router)
        tick = _make_tick()
        # Both signals have same uncertainty (0.0) → equal weights → avg confidence
        signals = [
            _make_signal(side=Side.BUY, confidence=0.60, strategy_name="a", model_uncertainty=0.0),
            _make_signal(side=Side.BUY, confidence=0.80, strategy_name="b", model_uncertainty=0.0),
        ]
        result = weighter.blend(tick, signals)
        assert result is not None
        assert result.confidence == pytest.approx(0.70, abs=1e-6)

    def test_empty_signals_returns_none(self):
        weighter = EnsembleWeighter(_make_router())
        result = weighter.blend(_make_tick(), [])
        assert result is None


# ---------------------------------------------------------------------------
# Conflict resolution
# ---------------------------------------------------------------------------

class TestConflictResolution:
    def _make_conflict_signals(
        self,
        buy_weight_high: bool = True,
        ratio: float = 2.0,
    ) -> tuple[list[Signal], list[Signal]]:
        """Return (buy_signals, sell_signals) with specified weight ratio."""
        return (
            [_make_signal(side=Side.BUY, strategy_name="buy_strat", model_uncertainty=0.0)],
            [_make_signal(side=Side.SELL, strategy_name="sell_strat", model_uncertainty=0.0)],
        )

    def test_dominant_buy_wins_when_ratio_above_threshold(self):
        router = MagicMock()
        # BUY strategy has win_rate=0.9, SELL has 0.1 → ratio = 0.9/0.1 = 9 >> 1.5
        def perf_for(name: str):
            p = MagicMock()
            p.win_rate = 0.9 if "buy" in name else 0.1
            return p

        router.get_performance.side_effect = perf_for

        weighter = EnsembleWeighter(router)
        tick = _make_tick()
        signals = [
            _make_signal(side=Side.BUY, strategy_name="buy_strat", model_uncertainty=0.0, confidence=0.80),
            _make_signal(side=Side.SELL, strategy_name="sell_strat", model_uncertainty=0.0, confidence=0.80),
        ]
        result = weighter.blend(tick, signals)
        assert result is not None
        assert result.side == Side.BUY

    def test_abstain_when_ratio_at_or_below_threshold(self):
        router = MagicMock()
        # Equal win_rates → ratio = 1.0 < CONFLICT_DOMINANCE_THRESHOLD
        perf = MagicMock()
        perf.win_rate = 0.5
        router.get_performance.return_value = perf

        weighter = EnsembleWeighter(router)
        tick = _make_tick()
        signals = [
            _make_signal(side=Side.BUY, strategy_name="a", model_uncertainty=0.0),
            _make_signal(side=Side.SELL, strategy_name="b", model_uncertainty=0.0),
        ]
        result = weighter.blend(tick, signals)
        assert result is None


# ---------------------------------------------------------------------------
# Deduplication
# ---------------------------------------------------------------------------

class TestDeduplication:
    def test_second_signal_within_dedup_window_suppressed(self):
        router = _make_router()
        weighter = EnsembleWeighter(router)
        symbol = "ETH-YES"
        ts1 = 1_000_000
        ts2 = ts1 + DEDUP_WINDOW_MS - 1  # still within window

        tick1 = _make_tick(symbol=symbol, timestamp_ms=ts1)
        tick2 = _make_tick(symbol=symbol, timestamp_ms=ts2)

        sig = _make_signal(symbol=symbol, timestamp_ms=ts1)
        first = weighter.blend(tick1, [sig])
        assert first is not None  # first call passes

        sig2 = _make_signal(symbol=symbol, timestamp_ms=ts2)
        second = weighter.blend(tick2, [sig2])
        assert second is None  # suppressed

    def test_signal_after_dedup_window_passes(self):
        router = _make_router()
        weighter = EnsembleWeighter(router)
        symbol = "ETH-YES"
        ts1 = 1_000_000
        ts2 = ts1 + DEDUP_WINDOW_MS + 1  # outside window

        tick1 = _make_tick(symbol=symbol, timestamp_ms=ts1)
        tick2 = _make_tick(symbol=symbol, timestamp_ms=ts2)

        sig1 = _make_signal(symbol=symbol, timestamp_ms=ts1)
        weighter.blend(tick1, [sig1])

        sig2 = _make_signal(symbol=symbol, timestamp_ms=ts2)
        result = weighter.blend(tick2, [sig2])
        assert result is not None

    def test_dedup_timer_updated_after_conflict_resolution(self):
        """After a conflict is resolved and a signal emitted, the timer is set."""
        router = MagicMock()
        def perf_for(name: str):
            p = MagicMock()
            p.win_rate = 0.9 if "buy" in name else 0.1
            return p
        router.get_performance.side_effect = perf_for

        weighter = EnsembleWeighter(router)
        symbol = "SOL-YES"
        ts1 = 2_000_000
        ts2 = ts1 + DEDUP_WINDOW_MS - 1

        tick1 = _make_tick(symbol=symbol, timestamp_ms=ts1)
        conflict_signals = [
            _make_signal(side=Side.BUY, strategy_name="buy_strat", symbol=symbol,
                         model_uncertainty=0.0, confidence=0.80, timestamp_ms=ts1),
            _make_signal(side=Side.SELL, strategy_name="sell_strat", symbol=symbol,
                         model_uncertainty=0.0, confidence=0.80, timestamp_ms=ts1),
        ]
        first = weighter.blend(tick1, conflict_signals)
        assert first is not None  # conflict resolved → BUY emitted

        # Immediate follow-up within dedup window should be suppressed
        tick2 = _make_tick(symbol=symbol, timestamp_ms=ts2)
        sig2 = _make_signal(side=Side.BUY, strategy_name="buy_strat", symbol=symbol,
                            model_uncertainty=0.0, confidence=0.80, timestamp_ms=ts2)
        second = weighter.blend(tick2, [sig2])
        assert second is None  # dedup timer was set by conflict resolution


# ---------------------------------------------------------------------------
# Below minimum confidence
# ---------------------------------------------------------------------------

class TestMinConfidence:
    def test_single_signal_below_min_confidence_dropped(self):
        router = _make_router()
        weighter = EnsembleWeighter(router)
        tick = _make_tick()
        sig = _make_signal(confidence=MIN_ENSEMBLE_CONFIDENCE - 0.01)
        result = weighter.blend(tick, [sig])
        assert result is None

    def test_single_signal_at_min_confidence_passes(self):
        router = _make_router()
        weighter = EnsembleWeighter(router)
        tick = _make_tick()
        sig = _make_signal(confidence=MIN_ENSEMBLE_CONFIDENCE)
        result = weighter.blend(tick, [sig])
        assert result is not None
