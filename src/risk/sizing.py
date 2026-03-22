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
    if not 0 < win_prob < 1:
        raise ValueError(f"win_prob must be in (0, 1), got {win_prob}")
    if loss_amount <= 0 or win_payout <= 0:
        return Decimal("0")

    q = 1.0 - win_prob
    b = win_payout / loss_amount
    kelly_f = (win_prob * b - q) / b
    kelly_f = max(0.0, kelly_f)  # Never bet when edge is negative

    return Decimal(str(round(float(bankroll) * kelly_f * fraction, 2)))


def polymarket_kelly_size(
    bankroll: Decimal,
    model_prob: Decimal,
    market_price: Decimal,
    fraction: float = 0.25,
) -> Decimal:
    """
    Kelly sizing for Polymarket binary markets.

    For a BUY YES at ``market_price`` p, net payouts per dollar risked are:
        win_payout  = 1 - p  (profit if YES resolves)
        loss_amount = p      (stake lost if NO resolves)
        f* = (model_prob - market_price) / (1 - market_price)

    For a BUY NO (equivalent to SELL YES) at market_price p:
        f* = (market_price - model_prob) / market_price

    Args:
        bankroll: Total available capital.
        model_prob: Your estimated true probability of YES (0 < model_prob < 1).
        market_price: Current YES price on Polymarket (0 < market_price < 1).
        fraction: Fractional Kelly multiplier (0.25 = quarter-Kelly default).

    Returns:
        Recommended position size in dollars, or Decimal("0") when edge is
        non-positive (i.e. model_prob <= market_price for a BUY YES).
    """
    if not Decimal("0") < model_prob < Decimal("1"):
        raise ValueError(f"model_prob must be in (0, 1), got {model_prob}")
    if not Decimal("0") < market_price < Decimal("1"):
        raise ValueError(f"market_price must be in (0, 1), got {market_price}")

    edge = model_prob - market_price
    if edge <= Decimal("0"):
        # No positive edge for a BUY YES position.
        return Decimal("0")

    kelly_f = edge / (Decimal("1") - market_price)
    kelly_f = max(Decimal("0"), kelly_f)

    return Decimal(str(round(float(bankroll) * float(kelly_f) * fraction, 2)))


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
