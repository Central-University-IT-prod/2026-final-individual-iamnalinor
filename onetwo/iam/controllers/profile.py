from typing import Annotated, cast

from dishka import FromDishka
from litestar import Controller, Request, get
from litestar.dto import DTOConfig, MsgspecDTO
from litestar.params import Parameter

from onetwo.iam.domain.protocols import UserRepo
from onetwo.iam.domain.types import User, UserID
from onetwo.shared.errors import NotFoundError
from onetwo.shared.id import UUIDRegex


class UserDTO(MsgspecDTO[User]):
    config = DTOConfig(
        exclude={"password_hash"},
        rename_strategy="camel",
    )


class ProfileController(Controller):
    path = "/profile"
    tags = ("Identity",)

    @get("/me", dto=UserDTO, summary="Get my profile")
    async def get_profile(
        self,
        request: Request,
        user_repo: FromDishka[UserRepo],
    ) -> User:
        user_id = cast("UserID", request.user)
        return await user_repo.get_by_id(user_id)

    @get(
        "/id/{user_id:str}",
        return_dto=UserDTO,
        summary="Get user by ID",
    )
    async def get_by_id(
        self,
        user_id: Annotated[UserID, Parameter(pattern=UUIDRegex)],
        user_repo: FromDishka[UserRepo],
    ) -> User:
        return await user_repo.get_by_id(user_id)

    @get(
        "/{username:str}",
        return_dto=UserDTO,
        summary="Get user by username",
    )
    async def get_by_username(
        self,
        username: str,
        user_repo: FromDishka[UserRepo],
    ) -> User:
        user = await user_repo.find_by_username(username)
        if user is None:
            raise NotFoundError

        return user
