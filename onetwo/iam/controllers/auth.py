from typing import Annotated

from dishka import FromDishka
from litestar import Controller, post
from litestar.status_codes import HTTP_200_OK, HTTP_201_CREATED
from msgspec import Meta, Struct

from onetwo.iam.domain.errors import InvalidCredentialsError, UsernameExistsError
from onetwo.iam.domain.protocols import AuthTokenizer, PasswordHasher, UserRepo
from onetwo.iam.domain.types import User, UserID
from onetwo.shared.id import IdentifierConstraint, generate_id

type Username = Annotated[str, IdentifierConstraint]
type Password = Annotated[str, Meta(min_length=8)]


class RegisterRequest(Struct, rename="camel"):
    username: Username
    password: Password


class LoginRequest(Struct, rename="camel"):
    username: Username
    password: Password


class TokenResponse(Struct, rename="camel"):
    token: str


class AuthController(Controller):
    path = "/auth"
    tags = ("Identity",)
    security = ()

    @post(
        "/register",
        status_code=HTTP_201_CREATED,
        summary="Register new user and obtain auth token",
    )
    async def register(
        self,
        data: RegisterRequest,
        user_repo: FromDishka[UserRepo],
        password_hasher: FromDishka[PasswordHasher],
        tokenizer: FromDishka[AuthTokenizer],
    ) -> TokenResponse:
        existing_user = await user_repo.find_by_username(data.username)
        if existing_user is not None:
            raise UsernameExistsError

        user = User(
            id=UserID(generate_id()),
            username=data.username,
            password_hash=password_hasher.hash(data.password),
        )
        await user_repo.create(user)

        return TokenResponse(token=tokenizer.make_token(user.id))

    @post(
        "/login",
        status_code=HTTP_200_OK,
        summary="Authenticate and obtain auth token",
        security=[],
    )
    async def login(
        self,
        data: LoginRequest,
        user_repo: FromDishka[UserRepo],
        password_hasher: FromDishka[PasswordHasher],
        tokenizer: FromDishka[AuthTokenizer],
    ) -> TokenResponse:
        user: User | None = await user_repo.find_by_username(data.username)
        if user is None:
            raise InvalidCredentialsError

        if not password_hasher.verify(
            password=data.password,
            password_hash=user.password_hash,
        ):
            raise InvalidCredentialsError

        return TokenResponse(token=tokenizer.make_token(user.id))
