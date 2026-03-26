import os
import secrets
from dataclasses import dataclass
from pathlib import Path

import fuente
from fuente.sources.dotenv import DotenvSource
from fuente.sources.env import EnvSource
from fuente.sources.flat import FlatSource


@dataclass
class Config:
    database_url: str
    clickhouse_url: str
    redis_url: str
    mattermost_url: str
    mattermost_bot_token: str
    mattermost_team: str
    smtp_url: str
    auth_token_key: str
    project_token_key: str
    decision_token_key: str
    smtp_from_email: str = "onetwo@localhost"
    auth_token_ttl: int = 60 * 60 * 24 * 30  # 30 days


class DockerSecretsSource(FlatSource):
    def _gen_key(self, prefix: str, path: list[str]) -> str:
        return prefix + self._sep.join(x.lower() for x in path)

    def _load_raw(self) -> dict[str, str]:
        secrets_path = Path("/run/secrets" if "DOCKER" in os.environ else "secrets")
        return {
            file.stem: file.read_text().strip()
            for file in secrets_path.rglob("*")
            if file.is_file()
        }


def get_config() -> Config:
    return fuente.load(
        EnvSource(),
        DotenvSource(path=".env", prefix=""),
        DockerSecretsSource(),
        config=Config,
    )


def get_test_config() -> Config:
    return Config(
        database_url="sqlite+aiosqlite:///:memory:",
        clickhouse_url="",
        redis_url="",
        auth_token_key=secrets.token_hex(32),
        project_token_key=secrets.token_hex(32),
        decision_token_key=secrets.token_hex(32),
        mattermost_url="",
        mattermost_bot_token="",
        mattermost_team="",
        smtp_url="",
    )
