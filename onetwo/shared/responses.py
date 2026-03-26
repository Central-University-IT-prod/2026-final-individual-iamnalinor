from typing import Any

import msgspec
from litestar import Response
from litestar.response.base import MEDIA_TYPE_APPLICATION_JSON_PATTERN
from litestar.serialization import default_serializer
from litestar.types import Serializer


class DecimalAsFloatJSONResponse(Response):
    def render(
        self,
        content: Any,
        media_type: str,
        enc_hook: Serializer = default_serializer,
    ) -> bytes:
        if isinstance(content, bytes):  # for OpenAPI docs
            return content

        if MEDIA_TYPE_APPLICATION_JSON_PATTERN.match(media_type):
            encoder = msgspec.json.Encoder(enc_hook=enc_hook, decimal_format="number")
            return encoder.encode(content)

        return super().render(content, media_type, enc_hook)
