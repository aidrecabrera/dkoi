from typing import Any
import cbor2


def to_cbor(payload: dict[str, Any]) -> bytes:
    return cbor2.dumps(payload)
