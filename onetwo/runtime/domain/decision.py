import functools
from collections.abc import Iterable
from decimal import Decimal
from functools import lru_cache
from typing import Any, Literal

import mmh3
import structlog
from rule_engine import Rule
from rule_engine.errors import EvaluationError

from onetwo.experiments.public import (
    ExperimentID,
    ExperimentStatus,
    ExperimentWithOptions,
)
from onetwo.runtime.domain.types import Decision, ExperimentParticipation

EXPERIMENT_CANDIDATES_STATUSES = {
    ExperimentStatus.RUNNING,
    ExperimentStatus.PAUSED,
    ExperimentStatus.FINISHED,
}
HASH_MOD = 100_000  # 10 ** MAX_DECIMAL_PRECISION

logger = structlog.get_logger()


def order_experiments(
    experiments: Iterable[ExperimentWithOptions],
) -> list[ExperimentWithOptions]:
    return sorted(experiments, key=lambda x: (-x.options.priority, x.id))


@lru_cache(maxsize=1024)
def compile_rule(rule: str) -> Rule:
    return Rule(rule)


def format_hash_key(
    experiment_id: ExperimentID,
    user_id: str,
    purpose: Literal["participation", "variant"],
) -> str:
    return f"{experiment_id}:{user_id}:{purpose}"


def is_selected_for_experiment(
    experiment: ExperimentWithOptions,
    user_id: str,
    user_attributes: dict[str, Any],
) -> bool:
    # Safety check
    if experiment.status not in EXPERIMENT_CANDIDATES_STATUSES:
        logger.error(
            "decision_experiment_not_candidate",
            experiment_id=experiment.id,
            user_id=user_id,
            user_attributes=user_attributes,
        )
        return False

    if experiment.options.attributes_query is not None:
        matched = False
        error = None

        try:
            rule = compile_rule(experiment.options.attributes_query)
            matched = rule.matches(user_attributes)
        except EvaluationError as e:
            error = str(e)

        if not matched:
            logger.debug(
                "decision_attributes_query_no_match",
                experiment_id=experiment.id,
                user_id=user_id,
                user_attributes=user_attributes,
                attributes_query=experiment.options.attributes_query,
                error=error,
            )
            return False

    participation_hash = (
        mmh3.hash128(
            format_hash_key(experiment.id, user_id, "participation"),
            signed=False,
        )
        % HASH_MOD
    )
    threshold = HASH_MOD * experiment.traffic_share

    return participation_hash < threshold


def make_decision(
    experiment_candidates: list[ExperimentWithOptions],
    experiments_per_user: int,
    user_id: str,
    user_attributes: dict[str, str],
) -> Decision:
    """
    Make a decision about experiments user is participating.

    `experiment_candidates` MUST contain experiments only in RUNNING, PAUSED
    or FINISHED statuses. These are described in `EXPERIMENT_CANDIDATES_STATUSES`.

    The algorithm:

    1. Select experiments for the user. This includes:
    - user_attributes match experiment attributes query;
    - murmurhash3 % 100_000 from user ID and experiment ID is less than
    traffic_share * 100_000.
    These are considered as **selected** experiments.

    2. Order experiments by priority in decreasing order. If priorities are equal,
    order by `experiment_id` to make the order consistent.

    3. Select first `experiments_per_user` experiments. These are considered
    as experiments user is **affected** by.

    4. Skip experiments not in RUNNING status. Remaining are
    considered as experiments user is **participating**.

    5. For each experiment, select a variant according to their weights.
    Variant weights MUST sum to 1.0. Each feature flag MUST have at most
    one experiment in RUNNING status.
    """

    selected_experiments = order_experiments(
        filter(
            functools.partial(
                is_selected_for_experiment,
                user_id=user_id,
                user_attributes=user_attributes,
            ),
            experiment_candidates,
        )
    )

    logger.debug(
        "decision_user_selected_by_experiments",
        user_id=user_id,
        user_attributes=user_attributes,
        experiment_ids=[experiment.id for experiment in selected_experiments],
        experiments_per_user=experiments_per_user,
    )

    affected_experiments = selected_experiments[:experiments_per_user]

    decision = Decision(user_id=user_id, participations=[])

    for experiment in affected_experiments:
        if experiment.status != ExperimentStatus.RUNNING:
            logger.debug(
                "decision_experiment_skipped",
                user_id=user_id,
                experiment_id=experiment.id,
                status=experiment.status,
            )
            continue

        variant_hash = (
            mmh3.hash128(
                format_hash_key(experiment.id, user_id, "variant"),
                signed=False,
            )
            % HASH_MOD
        )
        cumulative_weight = Decimal(0)

        for variant in experiment.options.variants:
            cumulative_weight += Decimal(variant.weight)
            if variant_hash < cumulative_weight * HASH_MOD:
                decision.participations.append(
                    ExperimentParticipation(
                        experiment_id=experiment.id,
                        variant=variant,
                        flag_name=experiment.options.flag_name,
                    )
                )
                break
        else:
            logger.error(
                "decision_variant_not_found",
                experiment_id=experiment.id,
                user_id=user_id,
                variant_hash=variant_hash,
                cumulative_weight=cumulative_weight,
            )

    return decision
