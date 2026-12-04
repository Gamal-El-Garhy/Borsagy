from typing import Any

from .ports import IEventSubscriber


class EventBus:
    """In-process pub/sub with no third-party or I/O imports."""

    def __init__(self) -> None:
        self._subscribers: list[IEventSubscriber] = []

    def subscribe(self, subscriber: IEventSubscriber) -> None:
        if subscriber not in self._subscribers:
            self._subscribers.append(subscriber)

    def unsubscribe(self, subscriber: IEventSubscriber) -> None:
        if subscriber in self._subscribers:
            self._subscribers.remove(subscriber)

    def publish(self, event: Any) -> None:
        for subscriber in tuple(self._subscribers):
            subscriber.handle(event)
