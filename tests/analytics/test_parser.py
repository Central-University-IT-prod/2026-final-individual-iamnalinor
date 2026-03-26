import pytest

from onetwo.analytics.domain.errors import QueryParseError
from onetwo.analytics.domain.parser import MetricQueryParser, parse_duration_seconds
from onetwo.analytics.domain.types import (
    AggregationKind,
    AggregationQuery,
    SubsetAggregationQuery,
    SubsetAnchor,
    SubsetOperation,
)
from onetwo.experiments.public import EventAttributeType, EventType, ProjectID


def event_types_click_and_latency() -> list[EventType]:
    return [
        EventType(
            project_id=ProjectID("p1"),
            name="click",
            attribute_types={},
            table_name="events_click",
        ),
        EventType(
            project_id=ProjectID("p1"),
            name="signup",
            attribute_types={},
            table_name="events_signup",
        ),
        EventType(
            project_id=ProjectID("p1"),
            name="purchase",
            attribute_types={"amount": EventAttributeType.INT},
            table_name="events_purchase",
        ),
        EventType(
            project_id=ProjectID("p1"),
            name="view",
            attribute_types={"latency": EventAttributeType.FLOAT},
            table_name="events_view",
        ),
    ]


def test_parse_duration_seconds_days() -> None:
    assert parse_duration_seconds("7d") == 7 * 86400
    assert parse_duration_seconds("1d") == 86400


def test_parse_duration_seconds_hours() -> None:
    assert parse_duration_seconds("1h") == 3600
    assert parse_duration_seconds("24h") == 24 * 3600


def test_parse_duration_seconds_minutes() -> None:
    assert parse_duration_seconds("30m") == 30 * 60
    assert parse_duration_seconds("1m") == 60


def test_parse_duration_seconds_invalid_format_raises() -> None:
    with pytest.raises(QueryParseError) as exc_info:
        parse_duration_seconds("7")
    assert "invalid duration" in exc_info.value.message

    with pytest.raises(QueryParseError):
        parse_duration_seconds("7x")

    with pytest.raises(QueryParseError):
        parse_duration_seconds("abc")


def test_parse_count_over_event_source() -> None:
    event_types = event_types_click_and_latency()
    parser = MetricQueryParser(event_types)
    result = parser.parse("count(click)")

    assert isinstance(result, AggregationQuery)
    assert result.kind == AggregationKind.COUNT
    assert result.source == "click"
    assert result.attribute is None
    assert result.percentile is None


def test_parse_mean_over_attribute() -> None:
    event_types = event_types_click_and_latency()
    parser = MetricQueryParser(event_types)
    result = parser.parse("mean(view.latency)")

    assert isinstance(result, AggregationQuery)
    assert result.kind == AggregationKind.MEAN
    assert result.source == "view"
    assert result.attribute == "latency"
    assert result.percentile is None


def test_parse_sum_over_attribute() -> None:
    event_types = event_types_click_and_latency()
    parser = MetricQueryParser(event_types)
    result = parser.parse("sum(purchase.amount)")

    assert isinstance(result, AggregationQuery)
    assert result.kind == AggregationKind.SUM
    assert result.source == "purchase"
    assert result.attribute == "amount"


def test_parse_percentile() -> None:
    event_types = event_types_click_and_latency()
    parser = MetricQueryParser(event_types)
    result = parser.parse("p50(view.latency)")

    assert isinstance(result, AggregationQuery)
    assert result.kind == AggregationKind.PERCENTILE
    assert result.percentile == 50
    assert result.source == "view"
    assert result.attribute == "latency"


def test_parse_count_unique_in() -> None:
    event_types = event_types_click_and_latency()
    parser = MetricQueryParser(event_types)
    result = parser.parse(
        "count(count_unique_in(subset_first(signup), click, within('7d')))",
    )

    assert isinstance(result, SubsetAggregationQuery)
    assert result.subset_source == "signup"
    assert result.subset_anchor == SubsetAnchor.FIRST
    assert result.target_query.source == "click"
    assert result.target_query.kind == AggregationKind.COUNT
    assert result.operation == SubsetOperation.COUNT_UNIQUE_IN
    assert result.window.start_sec == 0
    assert result.window.end_sec == 7 * 86400


def test_parse_count_in_with_between() -> None:
    event_types = event_types_click_and_latency()
    parser = MetricQueryParser(event_types)
    result = parser.parse(
        "count(count_in(subset_last(purchase), view, between('0d', '1d')))",
    )

    assert isinstance(result, SubsetAggregationQuery)
    assert result.subset_source == "purchase"
    assert result.subset_anchor == SubsetAnchor.LAST
    assert result.target_query.source == "view"
    assert result.target_query.kind == AggregationKind.COUNT
    assert result.operation == SubsetOperation.COUNT_IN
    assert result.window.start_sec == 0
    assert result.window.end_sec == 86400


def test_parse_unknown_source_raises() -> None:
    event_types = event_types_click_and_latency()
    parser = MetricQueryParser(event_types)

    with pytest.raises(QueryParseError) as exc_info:
        parser.parse("count(unknown_source)")
    assert "Unknown source" in exc_info.value.message


def test_parse_unknown_attribute_raises() -> None:
    event_types = event_types_click_and_latency()
    parser = MetricQueryParser(event_types)

    with pytest.raises(QueryParseError) as exc_info:
        parser.parse("mean(click.nonexistent)")
    assert "Unknown attribute" in exc_info.value.message


def test_parse_count_over_attribute_raises() -> None:
    event_types = event_types_click_and_latency()
    parser = MetricQueryParser(event_types)

    with pytest.raises(QueryParseError) as exc_info:
        parser.parse("count(view.latency)")
    assert "count() is supported only over event" in exc_info.value.message


def test_parse_invalid_syntax_raises() -> None:
    event_types = event_types_click_and_latency()
    parser = MetricQueryParser(event_types)

    with pytest.raises(QueryParseError) as exc_info:
        parser.parse("count(click")
    assert (
        "syntax" in exc_info.value.message.lower()
        or "Invalid" in exc_info.value.message
    )


def test_parse_not_aggregation_on_top_raises() -> None:
    event_types = event_types_click_and_latency()
    parser = MetricQueryParser(event_types)

    with pytest.raises(QueryParseError) as exc_info:
        parser.parse("click")
    assert "Top-level must be an aggregation" in exc_info.value.message


def test_parse_unknown_function_raises() -> None:
    event_types = event_types_click_and_latency()
    parser = MetricQueryParser(event_types)

    with pytest.raises(QueryParseError) as exc_info:
        parser.parse("unknown_func(click)")
    assert "Unknown function" in exc_info.value.message


def test_parse_between_invalid_order_raises() -> None:
    event_types = event_types_click_and_latency()
    parser = MetricQueryParser(event_types)

    with pytest.raises(QueryParseError) as exc_info:
        parser.parse(
            "count(count_in(subset_first(signup), click, between('7d', '1d')))",
        )
    assert "end > start" in exc_info.value.message
