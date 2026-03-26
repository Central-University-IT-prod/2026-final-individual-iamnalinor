from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from onetwo.iam.domain.protocols import UserRepo
from onetwo.iam.domain.types import User, UserID
from onetwo.iam.ports.models import UserModel
from onetwo.shared.errors import NotFoundError


def to_domain(row: UserModel) -> User:
    return User(
        id=UserID(row.id),
        username=row.username,
        password_hash=row.password_hash,
    )


def to_model(user: User) -> UserModel:
    return UserModel(
        id=user.id,
        username=user.username,
        password_hash=user.password_hash,
    )


class AlchemyUserRepo(UserRepo):
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def get_by_id(self, user_id: UserID) -> User:
        result = await self.session.execute(
            select(UserModel).where(UserModel.id == user_id),
        )

        row = result.scalar_one_or_none()
        if row is None:
            raise NotFoundError

        return to_domain(row)

    async def find_by_username(self, username: str) -> User | None:
        result = await self.session.execute(
            select(UserModel).where(UserModel.username == username),
        )
        row = result.scalar_one_or_none()
        return to_domain(row) if row is not None else None

    async def create(self, user: User) -> None:
        self.session.add(to_model(user))
        await self.session.flush()
