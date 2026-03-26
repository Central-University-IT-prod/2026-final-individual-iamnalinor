from datetime import datetime

from onetwo.experiments.public import EventAttributeType, EventType
from onetwo.runtime.domain.types import EventAttributeValue

RESERVED_EVENT_ATTRIBUTE_NAMES = frozenset(
    {
        "event_id",
        "sent_at",
        "received_at",
        "user_id",
        "participations",
    }
)


def validate_datetime(value: object) -> bool:
    if not isinstance(value, str):
        return False

    try:
        datetime.fromisoformat(value)
    except ValueError:
        return False
    else:
        return True


def get_validation_errors(
    event_type: EventType,
    attributes: dict[str, EventAttributeValue],
) -> list[str]:
    errors = []

    for name, type_ in event_type.attribute_types.items():
        value = attributes.get(name)
        if value is None:
            errors.append(f"Missing required attribute {name!r}")
            continue

        if type_ == EventAttributeType.INT and not isinstance(value, int):
            errors.append(f"Attribute {name!r} must be int")
            continue

        if type_ == EventAttributeType.FLOAT and not isinstance(value, float):
            errors.append(f"Attribute {name!r} must be float")
            continue

        if type_ == EventAttributeType.STRING and not isinstance(value, str):
            errors.append(f"Attribute {name!r} must be string")
            continue

        if type_ == EventAttributeType.DATETIME and not validate_datetime(value):
            errors.append(f"Attribute {name!r} is not a valid datetime")
            continue

    return errors
