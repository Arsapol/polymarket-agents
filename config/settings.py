"""Application configuration using pydantic-settings. Reads from .env file and env vars."""

from __future__ import annotations

from decimal import Decimal

from pydantic_settings import BaseSettings

from src.core.types import RiskLimits


class PolymarketConfig(BaseSettings):
    """Polymarket venue configuration."""

    private_key: str = ""
    api_key: str = ""
    api_secret: str = ""
    api_passphrase: str = ""
    chain_id: int = 137  # Polygon mainnet
    clob_url: str = "https://clob.polymarket.com"
    ws_url: str = "wss://ws-subscriptions-clob.polymarket.com/ws/market"

    model_config = {"env_prefix": "POLYMARKET_"}


class KalshiConfig(BaseSettings):
    """Kalshi venue configuration."""

    api_key: str = ""
    api_secret: str = ""
    base_url: str = "https://trading-api.kalshi.com/trade-api/v2"
    ws_url: str = "wss://trading-api.kalshi.com/trade-api/ws/v2"

    model_config = {"env_prefix": "KALSHI_"}


class BinanceConfig(BaseSettings):
    """Binance venue configuration (data feed only for MVP)."""

    api_key: str = ""
    api_secret: str = ""
    ws_url: str = "wss://stream.binance.com:9443/ws"

    model_config = {"env_prefix": "BINANCE_"}


class MonitoringConfig(BaseSettings):
    """Monitoring and alerting configuration."""

    discord_webhook_url: str = ""
    prometheus_port: int = 9090
    log_level: str = "INFO"

    model_config = {"env_prefix": "MONITORING_"}


class AppConfig(BaseSettings):
    """Top-level application configuration."""

    # Database
    db_path: str = "data/bot.db"

    # Risk limits (conservative defaults for MVP)
    max_position_per_market: Decimal = Decimal("50")
    max_total_exposure: Decimal = Decimal("200")
    max_daily_loss: Decimal = Decimal("50")
    max_concentration_pct: float = 0.25
    max_open_orders: int = 20
    max_drawdown_pct: float = 0.10
    cooldown_after_loss_streak: int = 300  # 5 minutes

    # Venues to enable
    enable_polymarket: bool = True
    enable_kalshi: bool = False
    enable_binance: bool = True  # Data feed

    model_config = {"env_prefix": "BOT_"}

    def to_risk_limits(self) -> RiskLimits:
        return RiskLimits(
            max_position_per_market=self.max_position_per_market,
            max_total_exposure=self.max_total_exposure,
            max_daily_loss=self.max_daily_loss,
            max_concentration_pct=self.max_concentration_pct,
            max_open_orders=self.max_open_orders,
            max_drawdown_pct=self.max_drawdown_pct,
            cooldown_after_loss_streak=self.cooldown_after_loss_streak,
        )
