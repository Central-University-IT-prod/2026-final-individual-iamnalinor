from typing import Protocol

from onetwo.notify.domain.types import NotificationMessage


class NotificationSender(Protocol):
    async def send(self, message: NotificationMessage) -> None: ...
