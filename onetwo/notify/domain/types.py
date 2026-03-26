from msgspec import Struct


class NotificationMessage(Struct):
    target: str
    header: str
    text: str
