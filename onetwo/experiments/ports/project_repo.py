from collections import defaultdict

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from onetwo.experiments.domain.protocols import ProjectRepo
from onetwo.experiments.domain.types import (
    Project,
    ProjectID,
    ProjectMember,
    ProjectMemberRole,
)
from onetwo.experiments.ports.models import ProjectModel, ProjectRoleModel
from onetwo.iam.public import UserID
from onetwo.shared.errors import NotFoundError


def to_domain(row: ProjectModel) -> Project:
    return Project(
        id=ProjectID(row.id),
        name=row.name,
        slug=row.slug,
        review_approves_required=row.review_approves_required,
        experiments_per_user=row.experiments_per_user,
    )


def to_model(project: Project) -> ProjectModel:
    return ProjectModel(
        id=project.id,
        name=project.name,
        slug=project.slug,
        review_approves_required=project.review_approves_required,
        experiments_per_user=project.experiments_per_user,
    )


class AlchemyProjectRepo(ProjectRepo):
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def list_all(self) -> list[Project]:
        result = await self.session.execute(select(ProjectModel))
        return [to_domain(row) for row in result.scalars().all()]

    async def list_by_user(self, user_id: UserID) -> list[Project]:
        result = await self.session.execute(
            select(ProjectModel)
            .join(ProjectRoleModel, ProjectRoleModel.project_id == ProjectModel.id)
            .where(ProjectRoleModel.user_id == user_id)
        )
        rows = result.scalars().unique().all()
        return [to_domain(row) for row in rows]

    async def get_by_id(self, project_id: ProjectID) -> Project:
        result = await self.session.execute(
            select(ProjectModel).where(ProjectModel.id == project_id),
        )
        row = result.scalar_one_or_none()
        if row is None:
            raise NotFoundError

        return to_domain(row)

    async def find_by_slug(self, slug: str) -> Project | None:
        result = await self.session.execute(
            select(ProjectModel).where(ProjectModel.slug == slug),
        )
        row = result.scalar_one_or_none()
        return to_domain(row) if row is not None else None

    async def create(self, project: Project) -> None:
        self.session.add(to_model(project))
        await self.session.flush()

    async def update(self, project: Project) -> None:
        result = await self.session.execute(
            select(ProjectModel).where(ProjectModel.id == project.id),
        )
        row = result.scalar_one_or_none()
        if row is None:
            raise NotFoundError

        row.name = project.name
        row.slug = project.slug
        row.review_approves_required = project.review_approves_required
        row.experiments_per_user = project.experiments_per_user
        await self.session.flush()

    async def delete(self, project_id: ProjectID) -> None:
        await self.session.execute(
            delete(ProjectModel).where(ProjectModel.id == project_id)
        )
        await self.session.flush()

    async def add_role(
        self,
        project_id: ProjectID,
        user_id: UserID,
        role: ProjectMemberRole,
    ) -> None:
        self.session.add(
            ProjectRoleModel(
                project_id=project_id,
                user_id=user_id,
                role=role,
            ),
        )
        await self.session.flush()

    async def list_roles(
        self,
        project_id: ProjectID,
        user_id: UserID,
    ) -> list[ProjectMemberRole]:
        result = await self.session.execute(
            select(ProjectRoleModel.role).where(
                ProjectRoleModel.project_id == project_id,
                ProjectRoleModel.user_id == user_id,
            ),
        )
        return list(result.scalars().all())

    async def remove_role(
        self,
        project_id: ProjectID,
        user_id: UserID,
        role: ProjectMemberRole,
    ) -> None:
        await self.session.execute(
            delete(ProjectRoleModel).where(
                ProjectRoleModel.project_id == project_id,
                ProjectRoleModel.user_id == user_id,
                ProjectRoleModel.role == role,
            ),
        )
        await self.session.flush()

    async def list_members(self, project_id: ProjectID) -> list[ProjectMember]:
        result = await self.session.execute(
            select(ProjectRoleModel).where(
                ProjectRoleModel.project_id == project_id,
            ),
        )

        members: dict[UserID, list[ProjectMemberRole]] = defaultdict(list)
        for row in result.scalars().all():
            members[UserID(row.user_id)].append(row.role)

        return [
            ProjectMember(
                project_id=project_id,
                user_id=UserID(user_id),
                roles=roles,
            )
            for user_id, roles in members.items()
        ]
