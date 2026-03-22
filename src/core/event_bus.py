"""Simple pub/sub event bus using asyncio queues.

For MVP this avoids external message queues (Redis, NATS, RabbitMQ).
Replace with Redis Streams or NATS when scaling to multi-process.
"""

from __future__ import annotations

import asyncio
from collections import defaultdict
from typing import Any


class EventBus:
    """In-process pub/sub using asyncio queues."""

    def __init__(self, max_queue_size: int = 10_000) -> None:
        self._subscribers: dict[str, list[asyncio.Queue[Any]]] = defaultdict(list)
        self._max_queue_size = max_queue_size

    def subscribe(self, channel: str) -> asyncio.Queue[Any]:
        queue: asyncio.Queue[Any] = asyncio.Queue(maxsize=self._max_queue_size)
        self._subscribers[channel].append(queue)
        return queue

    async def publish(self, channel: str, message: object) -> None:
        for queue in self._subscribers[channel]:
            try:
                queue.put_nowait(message)
            except asyncio.QueueFull:
                # Back-pressure: drop oldest message
                try:
                    queue.get_nowait()
                except asyncio.QueueEmpty:
                    pass
                queue.put_nowait(message)

    def unsubscribe(self, channel: str, queue: asyncio.Queue[Any]) -> None:
        subscribers = self._subscribers.get(channel, [])
        self._subscribers[channel] = [q for q in subscribers if q is not queue]
