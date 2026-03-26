import argon2

from onetwo.iam.domain.protocols import PasswordHasher


class Argon2PasswordHasher(PasswordHasher):
    def __init__(self) -> None:
        self.hasher = argon2.PasswordHasher()

    def hash(self, password: str) -> str:
        return self.hasher.hash(password)

    def verify(self, password: str, password_hash: str) -> bool:
        try:
            return self.hasher.verify(hash=password_hash, password=password)
        except argon2.exceptions.VerifyMismatchError:
            return False
