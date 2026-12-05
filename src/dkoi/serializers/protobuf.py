from typing import Any, cast
from google.protobuf.struct_pb2 import Struct


def to_protobuf(payload: dict[str, Any]) -> bytes:
    """serialize a json-like mapping as `google.protobuf.Struct`.

    nested mappings and arrays are supported, but arbitrary python objects are
    not.
    """
    s = Struct()
    s.update(payload)
    return cast(bytes, s.SerializeToString())
