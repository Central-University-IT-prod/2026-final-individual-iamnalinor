import json
from typing import cast

from pyseto import DecryptError, Key, Paseto, VerifyError

from onetwo.config import Config
from onetwo.iam.domain.protocols import AuthTokenizer
from onetwo.iam.domain.types import UserID
from onetwo.shared.errors import UnauthorizedError


class PasetoAuthTokenizer(AuthTokenizer):
    def __init__(self, config: Config) -> None:
        self.paseto = Paseto(exp=config.auth_token_ttl)
        self.key = Key.new(4, "local", config.auth_token_key.encode())

    def make_token(self, user_id: UserID) -> str:
        return self.paseto.encode(self.key, {"sub": user_id}).decode()

    def parse_token(self, token: str) -> UserID:
        try:
            decoded_token = self.paseto.decode(self.key, token)
        except (ValueError, DecryptError, VerifyError) as e:
            raise UnauthorizedError from e

        payload = cast("bytes", decoded_token.payload).decode()
        return json.loads(payload)["sub"]
