from datetime import UTC, datetime

import structlog
from dishka import FromDishka
from litestar import Request, post
from litestar.dto import DTOConfig, MsgspecDTO
from litestar.status_codes import HTTP_200_OK
from msgspec import Struct

from onetwo.experiments.public import ProjectCache, ProjectID
from onetwo.runtime.domain.event_meta import (
    EventMetaInfo,
    EventMetaRow,
    EventMetaStatus,
)
from onetwo.runtime.domain.events import get_validation_errors
from onetwo.runtime.domain.protocols import (
    DecisionTokenizer,
    EventMetaWriter,
    EventWriter,
)
from onetwo.runtime.domain.types import EventItem
from onetwo.shared import metrics

logger = structlog.get_logger()


class AddEventsRequest(Struct):
    decision_token: str
    events: list[EventItem]


class AddEventsDTO(MsgspecDTO[AddEventsRequest]):
    config = DTOConfig(rename_strategy="camel")


class AddEventsResponse(Struct, rename="camel"):
    accepted_count: int
    rejected_count: int
    event_errors: dict[str, list[str]]


@post(
    "/runtime/events",
    status_code=HTTP_200_OK,
    dto=AddEventsDTO,
    summary="Submit events",
    tags=["Runtime"],
    security=[{"Runtime": []}],
)
async def add_events_controller(
    request: Request,
    data: AddEventsRequest,
    decision_tokenizer: FromDishka[DecisionTokenizer],
    project_cache: FromDishka[ProjectCache],
    event_writer: FromDishka[EventWriter],
    event_meta_writer: FromDishka[EventMetaWriter],
) -> AddEventsResponse:
    project_id = ProjectID(request.state.project_id)
    received_at = datetime.now(UTC)

    decision = decision_tokenizer.parse_token(data.decision_token)
    participations = [
        (p.experiment_id, p.variant.name) for p in decision.participations
    ]
    event_types = {
        event_type.name: event_type
        for event_type in await project_cache.list_event_types(project_id)
    }

    accepted_count = 0
    rejected_count = 0
    event_errors = {}
    rejected_meta_rows: list[EventMetaRow] = []

    for event in data.events:
        if event.event_type not in event_types:
            rejected_count += 1
            event_errors[event.event_id] = ["Invalid event type"]

            rejected_meta_rows.append(
                EventMetaRow(
                    project_id=str(project_id),
                    user_id=decision.user_id,
                    event_type=event.event_type,
                    event_id=event.event_id,
                    sent_at=event.sent_at,
                    received_at=received_at,
                    latency_s=(received_at - event.sent_at).total_seconds(),
                    status=EventMetaStatus.REJECTED,
                    reason="Invalid event type",
                    participations=participations,
                )
            )

            continue

        event_type = event_types[event.event_type]

        errors = get_validation_errors(event_type, event.attributes)
        if len(errors) > 0:
            rejected_count += 1
            event_errors[event.event_id] = errors
            rejected_meta_rows.append(
                EventMetaRow(
                    project_id=str(project_id),
                    user_id=decision.user_id,
                    event_type=event_type.name,
                    event_id=event.event_id,
                    sent_at=event.sent_at,
                    received_at=received_at,
                    latency_s=(received_at - event.sent_at).total_seconds(),
                    status=EventMetaStatus.REJECTED,
                    reason=errors[0],
                    participations=participations,
                )
            )
            continue

        attributes = {
            "event_id": event.event_id,
            "sent_at": event.sent_at,
            "received_at": received_at,
            "user_id": decision.user_id,
            "participations": participations,
            **event.attributes,
        }
        await event_writer.store_event(
            event_type.table_name,
            attributes,
            meta=EventMetaInfo(
                project_id=str(project_id),
                event_type_name=event_type.name,
            ),
        )
        accepted_count += 1

    if rejected_meta_rows:
        await event_meta_writer.write(rejected_meta_rows)

    metrics.runtime_events_accepted_total.inc(accepted_count)
    logger.info(
        "runtime_events_batch",
        project_id=str(project_id),
        accepted_count=accepted_count,
        rejected_count=rejected_count,
    )
    return AddEventsResponse(
        accepted_count=accepted_count,
        rejected_count=rejected_count,
        event_errors=event_errors,
    )
