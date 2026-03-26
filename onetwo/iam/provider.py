from dishka import FromDishka, Provider, Scope, provide
from sqlalchemy.ext.asyncio import AsyncSession

from onetwo.config import Config
from onetwo.iam.domain.protocols import AuthTokenizer, PasswordHasher, UserRepo
from onetwo.iam.ports import AlchemyUserRepo, Argon2PasswordHasher, PasetoAuthTokenizer


class IAMProvider(Provider):
    scope = Scope.APP

    @provide
    def password_hasher(self) -> PasswordHasher:
        return Argon2PasswordHasher()

    @provide
    def paseto_user_tokenizer(self, config: FromDishka[Config]) -> AuthTokenizer:
        return PasetoAuthTokenizer(config)

    @provide(scope=Scope.REQUEST)
    def user_repo(self, session: FromDishka[AsyncSession]) -> UserRepo:
        return AlchemyUserRepo(session)
