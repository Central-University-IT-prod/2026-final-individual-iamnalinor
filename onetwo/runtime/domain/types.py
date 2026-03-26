from datetime import datetime

from msgspec import Struct

from onetwo.experiments.public import ExperimentID, ExperimentVariant

type EventAttributeValue = int | float | str
type EventAttributes = dict[str, EventAttributeValue]


class ExperimentParticipation(Struct):
    experiment_id: ExperimentID
    flag_name: str
    variant: ExperimentVariant


class Decision(Struct):
    user_id: str
    participations: list[ExperimentParticipation]


class EventItem(Struct):
    event_id: str
    event_type: str
    sent_at: datetime
    attributes: dict[str, EventAttributeValue]
