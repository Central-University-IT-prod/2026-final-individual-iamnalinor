from typing import Annotated, Any, ClassVar

from dishka import FromDishka
from litestar import Controller, Request, delete, get, post, put
from litestar.dto import DTOConfig, DTOData, MsgspecDTO
from litestar.params import Parameter
from litestar.status_codes import HTTP_200_OK, HTTP_201_CREATED, HTTP_204_NO_CONTENT
from msgspec import Struct

from onetwo.experiments.controllers.guards import project_permission_guard
from onetwo.experiments.domain.errors import (
    CannotRemoveLastAdminError,
    ProjectLinkedToFeatureFlagError,
    ProjectSlugExistsError,
)
from onetwo.experiments.domain.permissions import ProjectPermission
from onetwo.experiments.domain.protocols import (
    FeatureFlagRepo,
    ProjectRepo,
    ProjectTokenizer,
)
from onetwo.experiments.domain.types import (
    Project,
    ProjectID,
    ProjectMember,
    ProjectMemberRole,
)
from onetwo.iam.public import UserID
from onetwo.shared.cache_notifier import CacheEntityType, CacheNotifier
from onetwo.shared.id import UUIDRegex, generate_id


class ProjectDTO(MsgspecDTO[Project]):
    config = DTOConfig(rename_strategy="camel")


class ProjectWriteDTO(MsgspecDTO[Project]):
    config = DTOConfig(rename_strategy="camel", exclude={"id"})


class ProjectMemberDTO(MsgspecDTO[ProjectMember]):
    config = DTOConfig(rename_strategy="camel")


class ProjectRoleRequest(Struct, rename="camel"):
    user_id: UserID
    role: ProjectMemberRole


class ProjectTokenResponse(Struct, rename="camel"):
    token: str


class ProjectsController(Controller):
    path = "/projects"
    tags = ("Projects",)
    guards = (project_permission_guard,)
    opt: ClassVar[dict[str, Any]] = {
        "permission": ProjectPermission.VIEW,
    }

    @get(
        "",
        return_dto=ProjectDTO,
        permission=None,
        summary="List projects with view permission",
    )
    async def list_projects(
        self,
        request: Request,
        project_repo: FromDishka[ProjectRepo],
    ) -> list[Project]:
        user_id = UserID(request.user)
        return await project_repo.list_by_user(user_id)

    @get(
        "/{project_id:str}",
        return_dto=ProjectDTO,
        summary="Get project by ID",
    )
    async def get_project(
        self,
        project_id: Annotated[ProjectID, Parameter(pattern=UUIDRegex)],
        project_repo: FromDishka[ProjectRepo],
    ) -> Project:
        return await project_repo.get_by_id(project_id)

    @post(
        "",
        status=HTTP_201_CREATED,
        dto=ProjectWriteDTO,
        return_dto=ProjectDTO,
        permission=None,
        summary="Create project. You will be granted admin role",
    )
    async def create_project(
        self,
        notifier: FromDishka[CacheNotifier],
        request: Request,
        data: DTOData[Project],
        project_repo: FromDishka[ProjectRepo],
    ) -> Project:
        project = data.create_instance(id=ProjectID(generate_id()))
        existing_project = await project_repo.find_by_slug(project.slug)
        if existing_project is not None:
            raise ProjectSlugExistsError

        await project_repo.create(project)

        user_id = UserID(request.user)
        await project_repo.add_role(
            project_id=project.id,
            user_id=user_id,
            role=ProjectMemberRole.ADMIN,
        )

        await notifier.entity_updated(project.id, CacheEntityType.PROJECT)
        return project

    @put(
        "/{project_id:str}",
        dto=ProjectWriteDTO,
        return_dto=ProjectDTO,
        permission=ProjectPermission.EDIT_SETTINGS,
        summary="Update project settings",
    )
    async def update_project(
        self,
        notifier: FromDishka[CacheNotifier],
        project_id: Annotated[ProjectID, Parameter(pattern=UUIDRegex)],
        data: DTOData[Project],
        project_repo: FromDishka[ProjectRepo],
    ) -> Project:
        project = await project_repo.get_by_id(project_id)
        data.update_instance(project)

        existing_by_slug = await project_repo.find_by_slug(project.slug)
        if existing_by_slug is not None and existing_by_slug.id != project_id:
            raise ProjectSlugExistsError

        await project_repo.update(project)
        await notifier.entity_updated(project_id, CacheEntityType.PROJECT)
        return project

    @delete(
        "/{project_id:str}",
        permission=ProjectPermission.EDIT_SETTINGS,
        summary="Delete project; allowed only if there are no linked feature flags",
    )
    async def delete_project(
        self,
        notifier: FromDishka[CacheNotifier],
        project_id: Annotated[ProjectID, Parameter(pattern=UUIDRegex)],
        feature_flag_repo: FromDishka[FeatureFlagRepo],
        project_repo: FromDishka[ProjectRepo],
    ) -> None:
        feature_flags = await feature_flag_repo.list_by_project(project_id)
        if feature_flags:
            raise ProjectLinkedToFeatureFlagError(
                [feature_flag.name for feature_flag in feature_flags]
            )

        await project_repo.delete(project_id)
        await notifier.entity_updated(project_id, CacheEntityType.PROJECT)

    @get(
        "/{project_id:str}/members",
        return_dto=ProjectMemberDTO,
        summary="List project members and their roles",
    )
    async def list_members(
        self,
        project_id: Annotated[ProjectID, Parameter(pattern=UUIDRegex)],
        project_repo: FromDishka[ProjectRepo],
    ) -> list[ProjectMember]:
        return await project_repo.list_members(project_id)

    @post(
        "/{project_id:str}/roles/{user_id:str}/{role:str}",
        status=HTTP_201_CREATED,
        permission=ProjectPermission.EDIT_SETTINGS,
        summary="Add role for a user in the project",
    )
    async def add_role(
        self,
        project_id: Annotated[ProjectID, Parameter(pattern=UUIDRegex)],
        user_id: Annotated[UserID, Parameter(pattern=UUIDRegex)],
        role: ProjectMemberRole,
        project_repo: FromDishka[ProjectRepo],
    ) -> None:
        await project_repo.add_role(
            project_id=project_id,
            user_id=user_id,
            role=role,
        )

    @delete(
        "/{project_id:str}/roles/{user_id:str}/{role:str}",
        status=HTTP_204_NO_CONTENT,
        permission=ProjectPermission.EDIT_SETTINGS,
        summary="Remove role for a user in the project",
    )
    async def remove_role(
        self,
        request: Request,
        project_id: Annotated[ProjectID, Parameter(pattern=UUIDRegex)],
        user_id: Annotated[UserID, Parameter(pattern=UUIDRegex)],
        role: ProjectMemberRole,
        project_repo: FromDishka[ProjectRepo],
    ) -> None:
        current_user_id = UserID(request.user)

        if user_id == current_user_id and role == ProjectMemberRole.ADMIN:
            members = await project_repo.list_members(project_id)
            for member in members:
                if (
                    ProjectMemberRole.ADMIN in member.roles
                    and member.user_id != user_id
                ):
                    break
            else:
                raise CannotRemoveLastAdminError

        await project_repo.remove_role(project_id, user_id, role)

    @post(
        "/{project_id:str}/issueToken",
        status_code=HTTP_200_OK,
        permission=ProjectPermission.EDIT_SETTINGS,
        summary="Issue token for runtime API",
    )
    async def issue_token(
        self,
        project_id: Annotated[ProjectID, Parameter(pattern=UUIDRegex)],
        tokenizer: FromDishka[ProjectTokenizer],
    ) -> ProjectTokenResponse:
        token = tokenizer.make_token(project_id)
        return ProjectTokenResponse(token=token)
