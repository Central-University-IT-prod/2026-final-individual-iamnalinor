from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from onetwo.experiments.domain.protocols import FeatureFlagRepo
from onetwo.experiments.domain.types import FeatureFlag, ProjectID
from onetwo.experiments.ports.models import FeatureFlagModel
from onetwo.shared.errors import NotFoundError


def to_domain(row: FeatureFlagModel) -> FeatureFlag:
    return FeatureFlag(
        project_id=ProjectID(row.project_id),
        name=row.name,
        value=row.value,
    )


def to_model(flag: FeatureFlag) -> FeatureFlagModel:
    return FeatureFlagModel(
        project_id=flag.project_id,
        name=flag.name,
        value=flag.value,
    )


class AlchemyFeatureFlagRepo(FeatureFlagRepo):
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def list_by_project(self, project_id: ProjectID) -> list[FeatureFlag]:
        result = await self.session.execute(
            select(FeatureFlagModel).where(FeatureFlagModel.project_id == project_id),
        )
        return [to_domain(row) for row in result.scalars().all()]

    async def get_by_name(self, project_id: ProjectID, name: str) -> FeatureFlag:
        flag = await self.find_by_name(project_id, name)
        if flag is None:
            raise NotFoundError

        return flag

    async def find_by_name(
        self, project_id: ProjectID, name: str
    ) -> FeatureFlag | None:
        result = await self.session.execute(
            select(FeatureFlagModel).where(
                FeatureFlagModel.project_id == project_id,
                FeatureFlagModel.name == name,
            ),
        )
        row = result.scalar_one_or_none()
        return to_domain(row) if row is not None else None

    async def create(self, feature_flag: FeatureFlag) -> None:
        self.session.add(to_model(feature_flag))
        await self.session.flush()

    async def update_value(self, project_id: ProjectID, name: str, value: str) -> None:
        result = await self.session.execute(
            select(FeatureFlagModel).where(
                FeatureFlagModel.project_id == project_id,
                FeatureFlagModel.name == name,
            ),
        )
        row = result.scalar_one_or_none()
        if row is None:
            raise NotFoundError

        row.value = value
        await self.session.flush()

    async def delete(self, project_id: ProjectID, name: str) -> None:
        await self.session.execute(
            delete(FeatureFlagModel).where(
                FeatureFlagModel.project_id == project_id,
                FeatureFlagModel.name == name,
            ),
        )
        await self.session.flush()
