from datetime import datetime
from enum import StrEnum

from msgspec import Struct


class EventMetaStatus(StrEnum):
    ACCEPTED = "accepted"
    REJECTED = "rejected"
    DUPLICATED = "duplicated"


class EventMetaInfo(Struct):
    project_id: str
    event_type_name: str


class EventMetaRow(Struct):
    project_id: str
    user_id: str
    event_type: str
    event_id: str
    sent_at: datetime
    received_at: datetime
    latency_s: float
    status: EventMetaStatus
    reason: str | None
    participations: list[tuple[str, str]]
