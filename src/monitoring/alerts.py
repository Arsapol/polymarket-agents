"""Alert manager for sending notifications via Discord/Telegram webhooks."""

from __future__ import annotations

import aiohttp
import structlog

logger = structlog.get_logger()


class AlertManager:
    """Sends alerts via Discord or Telegram webhook."""

    def __init__(self, webhook_url: str) -> None:
        self._webhook_url = webhook_url

    async def send(self, level: str, message: str) -> None:
        """Send an alert message. Level: INFO, WARNING, CRITICAL."""
        payload = self._build_payload(level, message)
        try:
            async with aiohttp.ClientSession() as session:
                async with session.post(self._webhook_url, json=payload) as resp:
                    if resp.status >= 400:
                        logger.error("alert_send_failed", status=resp.status)
        except Exception as err:
            logger.error("alert_send_error", error=str(err))

    def _build_payload(self, level: str, message: str) -> dict:
        """Build webhook payload. Works for both Discord and generic webhooks."""
        prefix = {"INFO": "INFO", "WARNING": "WARNING", "CRITICAL": "CRITICAL"}.get(
            level, level
        )
        return {"content": f"[{prefix}] {message}"}

    async def trade_alert(self, venue: str, symbol: str, side: str, price: str, size: str) -> None:
        await self.send("INFO", f"Trade: {side} {size} {symbol} @ {price} on {venue}")

    async def risk_alert(self, message: str) -> None:
        await self.send("CRITICAL", f"RISK: {message}")

    async def system_alert(self, message: str) -> None:
        await self.send("WARNING", f"SYSTEM: {message}")
