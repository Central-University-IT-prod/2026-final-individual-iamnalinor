import json
from typing import cast

from pyseto import DecryptError, Key, Paseto, VerifyError

from onetwo.config import Config
from onetwo.experiments.domain.protocols import ProjectTokenizer
from onetwo.experiments.domain.types import ProjectID
from onetwo.shared.errors import UnauthorizedError


class PasetoProjectTokenizer(ProjectTokenizer):
    def __init__(self, config: Config) -> None:
        self.paseto = Paseto()
        self.key = Key.new(4, "local", config.project_token_key.encode())

    def make_token(self, project_id: ProjectID) -> str:
        return self.paseto.encode(self.key, {"sub": project_id}).decode()

    def parse_token(self, token: str) -> ProjectID:
        try:
            decoded_token = self.paseto.decode(self.key, token)
        except (ValueError, DecryptError, VerifyError) as e:
            raise UnauthorizedError from e

        payload = cast("bytes", decoded_token.payload).decode()
        return ProjectID(json.loads(payload)["sub"])
