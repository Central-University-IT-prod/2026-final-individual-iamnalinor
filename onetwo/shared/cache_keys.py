from onetwo.shared.cache_notifier import CacheEntityType

KEY_PREFIX = "project_cache"
CACHE_TTL_SECONDS = 60 * 5  # 5 minutes
PROJECT_CACHE_REDIS_DB = 3


def key_project(project_id: str) -> str:
    return f"{KEY_PREFIX}:project:{project_id}"


def key_feature_flags(project_id: str) -> str:
    return f"{KEY_PREFIX}:feature_flags:{project_id}"


def key_event_types(project_id: str) -> str:
    return f"{KEY_PREFIX}:event_types:{project_id}"


def key_experiments(project_id: str) -> str:
    return f"{KEY_PREFIX}:experiments:{project_id}"


def key_projects_list() -> str:
    return f"{KEY_PREFIX}:projects:list"


def get_keys_to_invalidate(
    project_id: str,
    entity_type: CacheEntityType,
) -> list[str]:
    if entity_type == CacheEntityType.FEATURE_FLAG:
        return [key_feature_flags(project_id)]

    if entity_type == CacheEntityType.EVENT_TYPE:
        return [key_event_types(project_id)]

    if entity_type == CacheEntityType.EXPERIMENT:
        return [key_experiments(project_id)]

    return [
        key_project(project_id),
        key_feature_flags(project_id),
        key_event_types(project_id),
        key_experiments(project_id),
        key_projects_list(),
    ]
