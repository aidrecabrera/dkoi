import json
import pytest
import cbor2
import msgpack
from dkoi.serializers import serialize
from dkoi.serializers.json import to_json
from dkoi.serializers.cbor import to_cbor
from dkoi.serializers.msgpack import to_msgpack
from dkoi.serializers.protobuf import to_protobuf


PAYLOAD = {"ts": 1710000000.0, "temperature": 22.5, "status": "RUNNING"}


def test_json_serializer() -> None:
    result = to_json(PAYLOAD)
    assert isinstance(result, bytes)
    parsed = json.loads(result)
    assert parsed["temperature"] == 22.5


def test_cbor_serializer() -> None:
    result = to_cbor(PAYLOAD)
    assert isinstance(result, bytes)
    parsed = cbor2.loads(result)
    assert parsed["status"] == "RUNNING"


def test_msgpack_serializer() -> None:
    result = to_msgpack(PAYLOAD)
    assert isinstance(result, bytes)
    parsed = msgpack.unpackb(result, raw=False)
    assert parsed["ts"] == 1710000000.0


def test_protobuf_serializer() -> None:
    result = to_protobuf(PAYLOAD)
    assert isinstance(result, bytes)
    assert len(result) > 0


def test_serialize_routes_correctly() -> None:
    for fmt in ("json", "cbor", "msgpack", "protobuf"):
        result = serialize(PAYLOAD, fmt)
        assert isinstance(result, bytes)


def test_serialize_unknown_format_raises() -> None:
    with pytest.raises(ValueError, match="Unknown format"):
        serialize(PAYLOAD, "avro")
