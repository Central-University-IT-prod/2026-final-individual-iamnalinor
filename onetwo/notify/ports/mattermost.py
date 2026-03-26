import httpx
import structlog
from litestar.status_codes import HTTP_404_NOT_FOUND

from onetwo.config import Config
from onetwo.notify.domain.protocols import NotificationSender
from onetwo.notify.domain.types import NotificationMessage

logger = structlog.get_logger()


class MattermostNotificationSender(NotificationSender):
    def __init__(self, config: Config) -> None:
        self.config = config
        self.channel_cache: dict[str, str] = {}

    async def send(self, message: NotificationMessage) -> None:
        if not (
            self.config.mattermost_url
            and self.config.mattermost_bot_token
            and self.config.mattermost_team
        ):
            msg = "Mattermost is not configured"
            raise RuntimeError(msg)

        async with httpx.AsyncClient(
            base_url="http://mattermost:8065",
            headers={"Authorization": f"Bearer {self.config.mattermost_bot_token}"},
            follow_redirects=True,
        ) as client:
            channel_id = await self.resolve_channel_id(client, message.target)
            if channel_id is None:
                return

            response = await client.post(
                "/api/v4/posts",
                json={"channel_id": channel_id, "message": message.text},
            )
            response.raise_for_status()

    async def resolve_channel_id(
        self,
        client: httpx.AsyncClient,
        channel_name: str,
    ) -> str | None:
        if channel_name in self.channel_cache:
            return self.channel_cache[channel_name]

        team_response = await client.get(
            f"/api/v4/teams/name/{self.config.mattermost_team}",
        )
        team_response.raise_for_status()
        team_id = team_response.json()["id"]

        channel_response = await client.get(
            f"/api/v4/teams/{team_id}/channels/name/{channel_name}",
        )
        if channel_response.status_code == HTTP_404_NOT_FOUND:
            logger.error("mattermost_channel_not_found", channel_name=channel_name)
            return None

        channel_response.raise_for_status()
        channel_id = channel_response.json()["id"]
        self.channel_cache[channel_name] = channel_id

        return channel_id
