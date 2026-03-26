from typing import TYPE_CHECKING, Any

from onetwo.shared.errors import (
    ConflictError,
    PermissionDeniedError,
)

if TYPE_CHECKING:
    from onetwo.experiments.domain.types import (
        ExperimentID,
        ExperimentStatus,
        ProjectPermission,
        ReviewStatus,
    )


class ProjectSlugExistsError(ConflictError):
    MESSAGE = "Project slug already exists"


class ProjectPermissionDeniedError(PermissionDeniedError):
    MESSAGE = "Lacking permission to perform this action"

    def __init__(
        self,
        required_permission: ProjectPermission,
        user_permissions: set[ProjectPermission],
    ) -> None:
        self.required_permission = required_permission
        self.user_permissions = user_permissions

    def get_response(self) -> dict[str, Any]:
        return {
            "error": self.MESSAGE,
            "requiredPermission": self.required_permission.value,
            "userPermissions": [p.value for p in self.user_permissions],
        }


class CannotRemoveLastAdminError(ConflictError):
    MESSAGE = "Cannot remove the last admin role from a project"


class FeatureFlagExistsError(ConflictError):
    MESSAGE = "Such feature flag already exists in the project"


class EventTypeExistsError(ConflictError):
    MESSAGE = "Such event type already exists in the project"


class ReservedAttributeNameError(ConflictError):
    MESSAGE = "Event attribute name is reserved for system use"

    def __init__(self, attribute_names: list[str]) -> None:
        self.attribute_names = attribute_names

    def get_response(self) -> dict[str, Any]:
        return {
            "error": self.MESSAGE,
            "attributeNames": self.attribute_names,
        }


class InvalidTransitionError(ConflictError):
    MESSAGE = "Such transition is not allowed"

    def __init__(
        self,
        current_status: ExperimentStatus,
        new_status: ExperimentStatus,
    ) -> None:
        self.current_status = current_status
        self.new_status = new_status

    def get_response(self) -> dict[str, Any]:
        return {
            "error": self.MESSAGE,
            "currentStatus": self.current_status.value,
            "newStatus": self.new_status.value,
        }


class UpdateInvalidStatusError(ConflictError):
    MESSAGE = "Updating experiment is not allowed in this status"


class ReviewNotActiveError(ConflictError):
    MESSAGE = "Experiment must be in review status for this method"


class ReviewNotFinishedError(ConflictError):
    MESSAGE = "Review must be in approved status to start experiment"

    def __init__(self, review_status: ReviewStatus) -> None:
        self.review_status = review_status

    def get_response(self) -> dict[str, Any]:
        return {
            "error": self.MESSAGE,
            "reviewStatus": self.review_status.value,
        }


class FeatureFlagAlreadyInUseError(ConflictError):
    MESSAGE = "Experiment with the same flag is already active"

    def __init__(self, experiment_id: ExperimentID) -> None:
        self.experiment_id = experiment_id

    def get_response(self) -> dict[str, Any]:
        return {
            "error": "Experiment with the same flag is already active",
            "experimentId": self.experiment_id,
        }


class ResolutionMissingError(ConflictError):
    MESSAGE = "Resolution must be set to finalize experiment"


class ProjectLinkedToFeatureFlagError(ConflictError):
    MESSAGE = "Project cannot be deleted while it is linked to a feature flag"

    def __init__(self, feature_flag_names: list[str]) -> None:
        self.feature_flag_names = feature_flag_names

    def get_response(self) -> dict[str, Any]:
        return {
            "error": "Project cannot be deleted while it's linked to a feature flag",
            "featureFlagNames": self.feature_flag_names,
        }


class FlagLinkedToExperimentError(ConflictError):
    MESSAGE = "Feature flag cannot be deleted while it is linked to an experiment"

    def __init__(self, experiment_ids: list[ExperimentID]) -> None:
        self.experiment_ids = experiment_ids

    def get_response(self) -> dict[str, Any]:
        return {
            "error": "Feature flag cannot be deleted while it's linked to experiment",
            "experimentIds": self.experiment_ids,
        }
