import math
from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager
from datetime import datetime

from asynch import Pool
from asynch.cursors import DictCursor

from onetwo.analytics.domain.protocols import EventReader
from onetwo.analytics.domain.types import (
    AggregationKind,
    AggregationQuery,
    ParsedQuery,
    QueryParams,
    SubsetAggregationQuery,
    SubsetAnchor,
    SubsetOperation,
    SubsetWindow,
)
from onetwo.experiments.public import EventType

TIMESTAMP_COLUMN = "sent_at"


def render_interval(seconds: int) -> str:
    return f"INTERVAL {seconds} SECOND"


def bind_datetime_for_clickhouse(dt: object) -> str:
    if isinstance(dt, datetime):
        fmt = dt.strftime("%Y-%m-%d %H:%M:%S.%f").rstrip("0").rstrip(".")
        return f"'{fmt}'"

    return str(dt)


def bind_params_into_sql(sql: str, sql_params: dict[str, object]) -> str:
    out = sql
    if "time_from" in sql_params:
        out = out.replace(
            "{time_from}", bind_datetime_for_clickhouse(sql_params["time_from"])
        )

    if "time_to" in sql_params:
        out = out.replace(
            "{time_to}", bind_datetime_for_clickhouse(sql_params["time_to"])
        )

    return out


def render_participation_filter(
    participations_column: str = "participations",
    variant_name: str | None = None,
) -> str:
    if variant_name is not None:
        return (
            f"arrayExists(x -> x.1 = toString({{experiment_id}}) "
            f"AND x.2 = toString({{variant_name}}), "
            f"{participations_column})"
        )

    return (
        f"arrayExists(x -> x.1 = toString({{experiment_id}}), {participations_column})"
    )


def render_conditions(params: QueryParams) -> list[str]:
    conditions = [
        f"{TIMESTAMP_COLUMN} >= {{time_from}}",
        f"{TIMESTAMP_COLUMN} < {{time_to}}",
    ]

    if params.experiment_id is not None:
        conditions.append(render_participation_filter(variant_name=params.variant_name))

    return conditions


def render_aggregation_select(
    column: str,
    query: AggregationQuery,
) -> str:
    if query.kind == AggregationKind.COUNT:
        return "count()"

    if query.kind == AggregationKind.MEAN:
        return f"avg(`{column}`)"

    if query.kind == AggregationKind.SUM:
        return f"sum(`{column}`)"

    if query.kind == AggregationKind.PERCENTILE and query.percentile is not None:
        level = query.percentile / 100
        return f"quantile({level})(`{column}`)"

    msg = f"Invalid aggregation: {query}"
    raise ValueError(msg)


def render_aggregation_sql(
    event_types: dict[str, EventType],
    query: AggregationQuery,
    params: QueryParams,
) -> str:
    event_table = event_types[query.source].table_name
    where_conditions = render_conditions(params)
    select_expression = render_aggregation_select(query.attribute or "event_id", query)
    return (
        f"SELECT {select_expression} AS value FROM `{event_table}` WHERE "
        + " AND ".join(where_conditions)
    )


def render_subset_cte(
    subset_table: str,
    where_conditions: list[str],
    anchor: SubsetAnchor,
) -> str:
    agg = "min" if anchor == SubsetAnchor.FIRST else "max"
    return (
        "subset AS (\n"
        f"  SELECT user_id, {agg}({TIMESTAMP_COLUMN}) AS subset_ts\n"
        f"  FROM `{subset_table}`\n"
        f"  WHERE " + " AND ".join(where_conditions) + "\n"
        "  GROUP BY user_id\n"
        ")"
    )


def render_user_subquery(
    target_table: str,
    operation: SubsetOperation,
    window: SubsetWindow,
    *,
    filter_by_participation: bool,
    variant_name: str | None = None,
) -> str:
    if operation == SubsetOperation.COUNT_UNIQUE_IN:
        value_expr = "max(target.event_id IS NOT NULL) AS user_value"
    else:
        value_expr = "count(target.event_id) AS user_value"

    start_interval = render_interval(window.start_sec)
    end_interval = render_interval(window.end_sec)
    join_condition = (
        f"target.{TIMESTAMP_COLUMN} >= subset.subset_ts + {start_interval} AND "
        f"target.{TIMESTAMP_COLUMN} < subset.subset_ts + {end_interval}"
    )

    if filter_by_participation:
        participation = render_participation_filter(
            "target.participations", variant_name=variant_name
        )
        on_clause = (
            f"target.user_id = subset.user_id AND {participation} AND {join_condition}"
        )
    else:
        on_clause = f"target.user_id = subset.user_id AND {join_condition}"

    return f"""
SELECT subset.user_id, {value_expr}
FROM subset
LEFT JOIN `{target_table}` target ON {on_clause}
GROUP BY subset.user_id
"""


def render_subset_sql(
    event_types: dict[str, EventType],
    query: SubsetAggregationQuery,
    params: QueryParams,
) -> str:
    subset_table = event_types[query.subset_source].table_name
    target_table = event_types[query.target_query.source].table_name

    subset_where = render_conditions(params)
    subset_cte = render_subset_cte(subset_table, subset_where, query.subset_anchor)

    filter_by_participation = params.experiment_id is not None
    user_subquery = render_user_subquery(
        target_table,
        query.operation,
        query.window,
        filter_by_participation=filter_by_participation,
        variant_name=params.variant_name,
    )
    final_expression = render_aggregation_select("user_value", query.target_query)

    return f"""
WITH {subset_cte}
SELECT {final_expression} AS value
FROM ({user_subquery})
"""


def render_sql(
    event_types: list[EventType],
    query: ParsedQuery,
    params: QueryParams,
) -> tuple[str, dict[str, object]]:
    event_types_mapping = {event_type.name: event_type for event_type in event_types}

    if isinstance(query, AggregationQuery):
        sql = render_aggregation_sql(event_types_mapping, query, params)
    else:
        sql = render_subset_sql(event_types_mapping, query, params)

    sql_params: dict[str, object] = {
        "time_from": params.time_from,
        "time_to": params.time_to,
    }
    if params.experiment_id is not None:
        sql_params["experiment_id"] = params.experiment_id
        if params.variant_name is not None:
            sql_params["variant_name"] = params.variant_name

    return (sql, sql_params)


class ClickhouseEventReader(EventReader):
    def __init__(self, pool: Pool) -> None:
        self.pool = pool

    @asynccontextmanager
    async def cursor(self) -> AsyncGenerator[DictCursor]:
        async with (
            self.pool.connection() as connection,
            connection.cursor(cursor=DictCursor) as cursor,
        ):
            yield cursor

    async def read_metric_value(
        self,
        event_types: list[EventType],
        query: ParsedQuery,
        params: QueryParams,
    ) -> float:
        sql, sql_params = render_sql(event_types, query, params)
        sql_bound = bind_params_into_sql(sql, sql_params)
        async with self.cursor() as cur:
            await cur.execute(sql_bound, sql_params)
            row = await cur.fetchone()

        if row is None or len(row) != 1:
            return 0

        value = next(iter(row.values()))
        if value is None:
            return 0

        if isinstance(value, float) and math.isnan(value):
            return 0

        return value


class MemoryEventReader(EventReader):
    async def read_metric_value(
        self,
        event_types: list[EventType],
        query: ParsedQuery,
        params: QueryParams,
    ) -> float:
        raise NotImplementedError
