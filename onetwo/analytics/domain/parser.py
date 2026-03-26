import ast
import re
from types import EllipsisType
from typing import cast

from onetwo.analytics.domain.errors import QueryParseError
from onetwo.analytics.domain.parser_types import (
    AggregationCall,
    DurationUnit,
    EventAttributeSeries,
    EventSeries,
    SubsetCountIn,
    SubsetCountUniqueIn,
    SubsetSeries,
)
from onetwo.analytics.domain.types import (
    AggregationKind,
    AggregationQuery,
    ParsedQuery,
    SubsetAggregationQuery,
    SubsetAnchor,
    SubsetOperation,
    SubsetWindow,
)
from onetwo.experiments.public import EventType

PERCENTILE_REGEX = r"p\d{1,2}"

FUNC_ARGS_COUNT = {
    # Subset functions
    "count_in": 3,
    "count_unique_in": 3,
    "subset_first": 1,
    "subset_last": 1,
    # Time-subset functions
    "between": 2,
    "within": 1,
    # Aggregation functions
    "count": 1,
    "mean": 1,
    PERCENTILE_REGEX: 1,
    "sum": 1,
}

MIN_DURATION_LENGTH = 2

DURATION_UNIT_SECONDS = {
    DurationUnit.DAY: 60 * 60 * 24,
    DurationUnit.HOUR: 60 * 60,
    DurationUnit.MINUTE: 60,
}

type ParserNodeResult = (
    AggregationCall
    | EventSeries
    | EventAttributeSeries
    | SubsetCountIn
    | SubsetCountUniqueIn
    | SubsetSeries
    | SubsetWindow
    | str
    | bytes
    | int
    | float
    | complex
    | bool
    | EllipsisType
    | None
)


def parse_duration_seconds(duration: str) -> int:
    m = re.match(r"^(\d+)([dhm])$", duration)
    if not m:
        msg = "invalid duration string format, expected <number><unit>"
        raise QueryParseError(msg)

    duration, unit = m.groups()
    return int(duration) * DURATION_UNIT_SECONDS[DurationUnit(unit)]


class MetricQueryParser(ast.NodeVisitor):
    def __init__(self, event_types: list[EventType]) -> None:
        self.event_types: dict[str, EventType] = {
            event_type.name: event_type for event_type in event_types
        }

    def has_source(self, name: str) -> bool:
        return name in self.event_types

    def has_attribute(self, source: str, attribute: str) -> bool:
        return attribute in self.event_types[source].attribute_types

    def parse(self, query: str) -> ParsedQuery:
        try:
            tree = ast.parse(query, mode="eval")
        except SyntaxError as e:
            msg = f"Invalid query syntax: {e.msg}"
            raise QueryParseError(msg, lineno=e.lineno, col=e.offset) from e

        call = self.visit(tree.body)
        if not isinstance(call, AggregationCall):
            msg = "Top-level must be an aggregation"
            raise QueryParseError(msg)

        if isinstance(call.argument, SubsetCountUniqueIn | SubsetCountIn):
            return self.build_subset(call, call.argument)

        return self.build_regular(call, call.argument)

    def generic_visit(self, node: ast.AST) -> ParserNodeResult:
        msg = f"Unsupported construct: {type(node).__name__}"
        raise QueryParseError(msg)

    def visit_Constant(self, node: ast.Constant) -> ParserNodeResult:
        return node.value

    def visit_Name(self, node: ast.Name) -> ParserNodeResult:
        if self.has_source(node.id):
            return EventSeries(source=node.id)

        msg = f"Unknown source '{node.id}'"
        raise QueryParseError(msg)

    def visit_Attribute(self, node: ast.Attribute) -> ParserNodeResult:
        if not isinstance(node.value, ast.Name):
            msg = "Field access only on source: source.attribute"
            raise QueryParseError(msg)

        source = node.value.id
        if not self.has_source(source):
            msg = f"Unknown source '{source}'"
            raise QueryParseError(msg)

        if not self.has_attribute(source, node.attr):
            msg = f"Unknown attribute '{node.attr}' of source '{source}'"
            raise QueryParseError(msg)

        return EventAttributeSeries(source=source, attribute=node.attr)

    def visit_Call(self, node: ast.Call) -> ParserNodeResult:
        if not isinstance(node.func, ast.Name):
            msg = "Only simple function calls allowed"
            raise QueryParseError(msg)

        func_map = {
            # Subset functions
            "count_unique_in": self.parse_count_unique_in,
            "count_in": self.parse_count_in,
            "subset_first": self.parse_subset_first,
            "subset_last": self.parse_subset_last,
            # Time subset functions
            "between": self.parse_between,
            "within": self.parse_within,
            # Aggregation functions
            "count": self.parse_aggregation,
            "mean": self.parse_aggregation,
            PERCENTILE_REGEX: self.parse_aggregation,  # percentile
            "sum": self.parse_aggregation,
        }

        func_name = node.func.id
        for pattern in func_map:
            if re.fullmatch(pattern, func_name):
                break
        else:
            msg = f"Unknown function '{func_name}'"
            raise QueryParseError(msg)

        args_count = FUNC_ARGS_COUNT[pattern]
        if len(node.args) != args_count or node.keywords:
            msg = f"{func_name}() expects exactly {args_count} positional arguments"
            raise QueryParseError(msg)

        if func_name in ("subset_first", "subset_last"):
            self.has_subset = True

        return func_map[pattern](node)

    def parse_subset_first(self, node: ast.Call) -> SubsetSeries:
        val = self.visit(node.args[0])
        if not isinstance(val, EventSeries):
            msg = "subset_first() argument must be an event source"
            raise QueryParseError(msg)
        return SubsetSeries(source=val.source, anchor=SubsetAnchor.FIRST)

    def parse_subset_last(self, node: ast.Call) -> SubsetSeries:
        val = self.visit(node.args[0])
        if not isinstance(val, EventSeries):
            msg = "subset_last() argument must be an event source"
            raise QueryParseError(msg)
        return SubsetSeries(source=val.source, anchor=SubsetAnchor.LAST)

    def parse_within(self, node: ast.Call) -> SubsetWindow:
        val = self.visit(node.args[0])
        if not isinstance(val, str):
            msg = "within() argument must be a string like '7d'"
            raise QueryParseError(msg)

        end_sec = parse_duration_seconds(val)
        return SubsetWindow(start_sec=0, end_sec=end_sec)

    def parse_between(self, node: ast.Call) -> SubsetWindow:
        start_sec = self.visit(node.args[0])
        end_sec = self.visit(node.args[1])
        if not isinstance(start_sec, str) or not isinstance(end_sec, str):
            msg = "between() arguments must be strings"
            raise QueryParseError(msg)

        start_sec = parse_duration_seconds(start_sec)
        end_sec = parse_duration_seconds(end_sec)
        if start_sec >= end_sec:
            msg = "between(start, end) requires end > start"
            raise QueryParseError(msg)

        return SubsetWindow(start_sec=start_sec, end_sec=end_sec)

    def parse_count_unique_in(self, node: ast.Call) -> SubsetCountUniqueIn:
        subset_value = self.visit(node.args[0])
        series_value = self.visit(node.args[1])
        window_value = self.visit(node.args[2])

        if not isinstance(subset_value, SubsetSeries):
            msg = (
                "count_unique_in() first argument must be "
                "subset_first(...) or subset_last(...)"
            )
            raise QueryParseError(msg)

        if not isinstance(series_value, EventSeries):
            msg = "count_unique_in() second argument must be an event source"
            raise QueryParseError(msg)

        if not isinstance(window_value, SubsetWindow):
            msg = "count_unique_in() third argument must be within(...) or between(...)"
            raise QueryParseError(msg)

        return SubsetCountUniqueIn(
            subset_source=subset_value.source,
            subset_anchor=subset_value.anchor,
            target_source=series_value.source,
            window=window_value,
        )

    def parse_count_in(self, node: ast.Call) -> SubsetCountIn:
        subset_value = self.visit(node.args[0])
        series_value = self.visit(node.args[1])
        window_value = self.visit(node.args[2])

        if not isinstance(subset_value, SubsetSeries):
            msg = (
                "count_in() first argument must be "
                "subset_first(...) or subset_last(...)"
            )
            raise QueryParseError(msg)

        if not isinstance(series_value, EventSeries):
            msg = "count_in() second argument must be an event source"
            raise QueryParseError(msg)

        if not isinstance(window_value, SubsetWindow):
            msg = "count_in() third argument must be within(...) or between(...)"
            raise QueryParseError(msg)

        return SubsetCountIn(
            subset_source=subset_value.source,
            subset_anchor=subset_value.anchor,
            target_source=series_value.source,
            window=window_value,
        )

    def parse_aggregation(self, node: ast.Call) -> AggregationCall:
        name = cast("ast.Name", node.func).id
        argument = self.visit(node.args[0])
        if not isinstance(
            argument,
            (EventSeries, EventAttributeSeries, SubsetCountUniqueIn, SubsetCountIn),
        ):
            msg = (
                f"{name}() argument must be an event source, an attribute, "
                "or a subset operation (count_unique_in/count_in)"
            )
            raise QueryParseError(msg)

        if name.startswith("p"):
            kind = AggregationKind.PERCENTILE
            percentile = int(name[1:])
        else:
            kind = AggregationKind(name)
            percentile = None

        return AggregationCall(kind=kind, argument=argument, percentile=percentile)

    def build_regular(
        self,
        call: AggregationCall,
        argument: EventSeries | EventAttributeSeries,
    ) -> AggregationQuery:
        is_count = call.kind == AggregationKind.COUNT
        attribute = (
            argument.attribute if isinstance(argument, EventAttributeSeries) else None
        )

        if is_count and attribute is not None:
            msg = "count() is supported only over event"
            raise QueryParseError(msg)

        if not is_count and attribute is None:
            msg = "aggregation over table is only supported for count()"
            raise QueryParseError(msg)

        return AggregationQuery(
            kind=call.kind,
            source=argument.source,
            attribute=attribute,
            percentile=call.percentile,
        )

    def build_subset(
        self,
        call: AggregationCall,
        argument: SubsetCountUniqueIn | SubsetCountIn,
    ) -> SubsetAggregationQuery:
        operation = (
            SubsetOperation.COUNT_UNIQUE_IN
            if isinstance(argument, SubsetCountUniqueIn)
            else SubsetOperation.COUNT_IN
        )

        return SubsetAggregationQuery(
            subset_source=argument.subset_source,
            subset_anchor=argument.subset_anchor,
            target_query=AggregationQuery(
                kind=call.kind,
                source=argument.target_source,
                attribute=None,
                percentile=call.percentile,
            ),
            operation=operation,
            window=argument.window,
        )
