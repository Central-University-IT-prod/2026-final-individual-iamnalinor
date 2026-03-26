import asyncio
import smtplib
from urllib.parse import urlparse

import structlog

from onetwo.config import Config
from onetwo.notify.domain.protocols import NotificationSender
from onetwo.notify.domain.types import NotificationMessage

logger = structlog.get_logger()


class EmailNotificationSender(NotificationSender):
    def __init__(self, config: Config) -> None:
        self.config = config

    async def send(self, message: NotificationMessage) -> None:
        await asyncio.to_thread(self.send_sync, message)

    def send_sync(self, message: NotificationMessage) -> None:
        parsed = urlparse(self.config.smtp_url)
        host = parsed.hostname
        port = parsed.port

        if not (host and port):
            msg = "SMTP is not configured"
            raise RuntimeError(msg)

        with smtplib.SMTP(host, port) as smtp:
            payload = (
                f"From: {self.config.smtp_from_email}\r\n"
                f"To: {message.target}\r\n"
                f"Subject: {message.header}\r\n"
                "\r\n"
                f"{message.text}\r\n"
            )
            smtp.sendmail(
                self.config.smtp_from_email,
                [message.target],
                payload,
            )
