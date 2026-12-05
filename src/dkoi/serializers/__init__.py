from typing import Any, Callable
from dkoi.serializers.json import to_json
from dkoi.serializers.cbor import to_cbor
from dkoi.serializers.msgpack import to_msgpack
from dkoi.serializers.protobuf import to_protobuf

_HANDLERS: dict[str, Callable[[dict[str, Any]], bytes]] = {
    "json": to_json,
    "cbor": to_cbor,
    "msgpack": to_msgpack,
    "protobuf": to_protobuf,
}
FORMATS = tuple(_HANDLERS)


def codec(fmt: str) -> Callable[[dict[str, Any]], bytes] | None:
    """The encoder of a format: a built-in one, or a codec plugin (a callable or an encode method)."""
    if fmt in _HANDLERS:
        return _HANDLERS[fmt]
    from dkoi.core.plugins import default_registry

    target = default_registry()._catalog["codec"].get(fmt)
    if target is None:
        return None
    encode = getattr(target, "encode", target)
    return encode if callable(encode) else None


def known_formats() -> list[str]:
    from dkoi.core.plugins import default_registry

    # protobuf-typed needs the device's message, so the transports encode it themselves
    return [*FORMATS, "protobuf-typed", *default_registry().names("codec")]


def serialize(payload: dict[str, Any], fmt: str = "json") -> bytes:
    handler = codec(fmt)
    if not handler:
        raise ValueError(f"Unknown format '{fmt}'")
    return handler(payload)
