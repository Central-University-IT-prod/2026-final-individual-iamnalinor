from typing import NewType

from msgspec import Struct

UserID = NewType("UserID", str)


class User(Struct):
    id: UserID
    username: str
    password_hash: str
