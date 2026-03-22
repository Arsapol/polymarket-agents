"""Tests for Kelly criterion and position sizing."""

from decimal import Decimal

from src.risk.sizing import fixed_fraction_size, kelly_size


class TestKellySize:
    def test_positive_edge_returns_nonzero(self) -> None:
        result = kelly_size(
            win_prob=0.6,
            win_payout=1.0,
            loss_amount=1.0,
            bankroll=Decimal("10000"),
            fraction=0.25,
        )
        assert result > Decimal("0")

    def test_no_edge_returns_zero(self) -> None:
        result = kelly_size(
            win_prob=0.5,
            win_payout=1.0,
            loss_amount=1.0,
            bankroll=Decimal("10000"),
            fraction=0.25,
        )
        assert result == Decimal("0")

    def test_negative_edge_returns_zero(self) -> None:
        result = kelly_size(
            win_prob=0.3,
            win_payout=1.0,
            loss_amount=1.0,
            bankroll=Decimal("10000"),
            fraction=0.25,
        )
        assert result == Decimal("0")

    def test_quarter_kelly_is_smaller_than_full(self) -> None:
        full = kelly_size(0.6, 1.0, 1.0, Decimal("10000"), fraction=1.0)
        quarter = kelly_size(0.6, 1.0, 1.0, Decimal("10000"), fraction=0.25)
        assert quarter < full

    def test_zero_bankroll_returns_zero(self) -> None:
        result = kelly_size(0.6, 1.0, 1.0, Decimal("0"), fraction=0.25)
        assert result == Decimal("0")

    def test_zero_loss_amount_returns_zero(self) -> None:
        result = kelly_size(0.6, 1.0, 0.0, Decimal("10000"), fraction=0.25)
        assert result == Decimal("0")


class TestFixedFractionSize:
    def test_default_2_percent(self) -> None:
        result = fixed_fraction_size(Decimal("10000"))
        assert result == Decimal("200")

    def test_custom_pct(self) -> None:
        result = fixed_fraction_size(Decimal("10000"), risk_pct=0.05)
        assert result == Decimal("500")

    def test_zero_bankroll(self) -> None:
        result = fixed_fraction_size(Decimal("0"))
        assert result == Decimal("0")
