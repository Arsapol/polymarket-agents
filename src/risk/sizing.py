"""Position sizing using Kelly Criterion and related methods."""

from __future__ import annotations

from decimal import Decimal


def kelly_size(
    win_prob: float,
    win_payout: float,
    loss_amount: float,
    bankroll: Decimal,
    fraction: float = 0.25,
) -> Decimal:
    """
    Kelly Criterion position sizing with fractional Kelly for safety.

    Args:
        win_prob: Probability of winning (0 to 1).
        win_payout: Amount won per dollar risked on a win.
        loss_amount: Amount lost per dollar risked on a loss.
        bankroll: Total available capital.
        fraction: Fraction of full Kelly to use (0.25 = quarter-Kelly).

    Returns:
        Recommended position size in dollars.

    Kelly fraction = (p * b - q) / b
    where p = win probability, q = 1-p, b = win/loss ratio
    """
    if loss_amount <= 0 or win_payout <= 0:
        return Decimal("0")

    q = 1.0 - win_prob
    b = win_payout / loss_amount
    kelly_f = (win_prob * b - q) / b
    kelly_f = max(0.0, kelly_f)  # Never bet when edge is negative

    return Decimal(str(round(float(bankroll) * kelly_f * fraction, 2)))


def fixed_fraction_size(
    bankroll: Decimal,
    risk_pct: float = 0.02,
) -> Decimal:
    """
    Simple fixed-fraction sizing: risk a fixed percentage of bankroll per trade.

    Args:
        bankroll: Total available capital.
        risk_pct: Percentage of bankroll to risk (0.02 = 2%).

    Returns:
        Recommended position size in dollars.
    """
    return Decimal(str(round(float(bankroll) * risk_pct, 2)))
