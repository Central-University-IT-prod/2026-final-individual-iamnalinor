import uuid

from msgspec import Meta


def generate_id() -> str:
    return str(uuid.uuid7())


# length >= 3, as "me" and "id" are reserved
NameConstraint = Meta(min_length=3, max_length=100)

# length <= 32 to prevent confusion with UUIDs which have length 36
IdentifierRegex = r"^[a-zA-Z][a-zA-Z0-9_]{2,31}$"
IdentifierConstraint = Meta(pattern=IdentifierRegex)

UUIDRegex = (
    r"^[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}$"
)
