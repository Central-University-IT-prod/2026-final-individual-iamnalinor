from typing import cast

import msgspec
from pyseto import DecryptError, Key, Paseto, VerifyError

from onetwo.config import Config
from onetwo.runtime.domain.errors import InvalidDecisionTokenError
from onetwo.runtime.domain.protocols import DecisionTokenizer
from onetwo.runtime.domain.types import Decision


class PasetoDecisionTokenizer(DecisionTokenizer):
    def __init__(self, config: Config) -> None:
        self.paseto = Paseto()
        self.key = Key.new(4, "local", config.project_token_key.encode())

    def make_token(self, decision: Decision) -> str:
        buffer = msgspec.msgpack.encode(decision)
        return self.paseto.encode(self.key, buffer).decode()

    def parse_token(self, token: str) -> Decision:
        try:
            buffer = self.paseto.decode(self.key, token)
        except (ValueError, DecryptError, VerifyError) as e:
            raise InvalidDecisionTokenError from e

        payload = cast("bytes", buffer.payload)
        return msgspec.msgpack.decode(payload, type=Decision)
