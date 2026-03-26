import msgspec


def validate_struct[T: msgspec.Struct](typ: type[T], data: T) -> None:
    msgspec.convert(msgspec.to_builtins(data), typ)
