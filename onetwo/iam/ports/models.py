from sqlalchemy import UUID
from sqlalchemy.orm import Mapped, mapped_column

from onetwo.shared.models import BaseWithID


class UserModel(BaseWithID):
    __tablename__ = "users"

    id: Mapped[str] = mapped_column(UUID(as_uuid=False), primary_key=True)
    username: Mapped[str] = mapped_column(nullable=False, unique=True)
    password_hash: Mapped[str] = mapped_column(nullable=False)
