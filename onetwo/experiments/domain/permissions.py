from onetwo.experiments.domain.errors import ProjectPermissionDeniedError
from onetwo.experiments.domain.protocols import ProjectRepo
from onetwo.experiments.domain.types import (
    ProjectID,
    ProjectMemberRole,
    ProjectPermission,
)
from onetwo.iam.public import UserID
from onetwo.shared.errors import NotFoundError

PERMISSIONS_BY_ROLE = {
    ProjectMemberRole.ADMIN: {
        ProjectPermission.VIEW,
        ProjectPermission.MANAGE_FEATURE_FLAGS,
        ProjectPermission.MANAGE_EXPERIMENTS,
        ProjectPermission.MANAGE_EVENT_TYPES,
        ProjectPermission.MANAGE_METRICS,
        ProjectPermission.REVIEW_EXPERIMENTS,
        ProjectPermission.EDIT_SETTINGS,
    },
    ProjectMemberRole.REVIEWER: {
        ProjectPermission.VIEW,
        ProjectPermission.REVIEW_EXPERIMENTS,
    },
    ProjectMemberRole.EXPERIMENTER: {
        ProjectPermission.VIEW,
        ProjectPermission.MANAGE_EXPERIMENTS,
    },
    ProjectMemberRole.VIEWER: {ProjectPermission.VIEW},
}


async def ensure_project_permission(
    project_id: ProjectID,
    user_id: UserID,
    required_permission: ProjectPermission,
    project_repo: ProjectRepo,
) -> None:
    user_roles = await project_repo.list_roles(project_id, user_id)
    if not user_roles:
        raise NotFoundError

    permissions: set[ProjectPermission] = set()
    for role in user_roles:
        permissions |= PERMISSIONS_BY_ROLE[role]

    if required_permission not in permissions:
        raise ProjectPermissionDeniedError(required_permission, permissions)
