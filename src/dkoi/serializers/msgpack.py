from typing import Any
import msgpack


def to_msgpack(payload: dict[str, Any]) -> bytes:
    return msgpack.packb(payload, use_bin_type=True)  # type: ignore[no-any-return]
