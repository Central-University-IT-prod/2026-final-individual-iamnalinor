from asynch import Connection

from onetwo.experiments.domain.protocols import EventTableManager
from onetwo.experiments.domain.types import EventAttributeType, EventType


def attribute_type_to_clickhouse(attribute_type: EventAttributeType) -> str:
    mapping = {
        EventAttributeType.INT: "Int64",
        EventAttributeType.FLOAT: "Float64",
        EventAttributeType.DATETIME: "DateTime64(3)",
        EventAttributeType.STRING: "String",
    }
    return mapping[attribute_type]


def create_event_table_ddl(event_type: EventType) -> str:
    parts = [
        "event_id String",
        "sent_at DateTime64(3)",
        "received_at DateTime64(3)",
        "user_id String",
        "participations Array(Tuple(String, String))",
    ]

    for attr_name, attr_type in event_type.attribute_types.items():
        clickhouse_type = attribute_type_to_clickhouse(attr_type)
        parts.append(f"`{attr_name}` {clickhouse_type}")

    columns = ", ".join(parts)
    return (
        f"CREATE TABLE IF NOT EXISTS `{event_type.table_name}` "
        f"({columns}) "
        "ENGINE = MergeTree() ORDER BY received_at"
    )


def drop_event_table_ddl(event_type: EventType) -> str:
    return f"DROP TABLE IF EXISTS `{event_type.table_name}`"


class ClickhouseEventTableManager(EventTableManager):
    def __init__(self, connection: Connection) -> None:
        self.connection = connection

    async def create_table(self, event_type: EventType) -> None:
        async with self.connection.cursor() as cursor:
            await cursor.execute(create_event_table_ddl(event_type))

    async def drop_table(self, event_type: EventType) -> None:
        async with self.connection.cursor() as cursor:
            await cursor.execute(drop_event_table_ddl(event_type))


class MemoryEventTableManager(EventTableManager):
    async def create_table(self, event_type: EventType) -> None:
        pass

    async def drop_table(self, event_type: EventType) -> None:
        pass
