from dishka import FromDishka, Provider, Scope, provide

from onetwo.config import Config
from onetwo.experiments.public import NotifyChannel
from onetwo.notify.ports import EmailNotificationSender, MattermostNotificationSender
from onetwo.notify.services import NotifierService


class NotifyProvider(Provider):
    scope = Scope.APP

    @provide
    def email_notification_sender(
        self, config: FromDishka[Config]
    ) -> EmailNotificationSender:
        return EmailNotificationSender(config)

    @provide
    def mattermost_notification_sender(
        self,
        config: FromDishka[Config],
    ) -> MattermostNotificationSender:
        return MattermostNotificationSender(config)

    @provide(scope=Scope.REQUEST)
    def notifier_service(
        self,
        email_sender: FromDishka[EmailNotificationSender],
        mattermost_sender: FromDishka[MattermostNotificationSender],
    ) -> NotifierService:
        return NotifierService(
            {
                NotifyChannel.EMAIL: email_sender,
                NotifyChannel.MATTERMOST: mattermost_sender,
            }
        )
