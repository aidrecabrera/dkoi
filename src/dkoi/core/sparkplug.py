import struct
from dataclasses import dataclass
from typing import Any

NAMESPACE = "spBv1.0"

# Sparkplug B DataType values (specification section 6.4.16)
INT32, INT64, UINT64, DOUBLE, BOOLEAN, STRING = 3, 4, 8, 10, 11, 12
_INT_TYPES = {1, 2, 3, 5, 6, 7}
_LONG_TYPES = {4, 8, 13}


@dataclass(frozen=True)
class Metric:
    name: str | None
    alias: int | None
    datatype: int
    value: Any
    timestamp: int | None = None


def datatype_of(type_name: str) -> int:
    kind = type_name.lower()
    if kind in {"float", "double", "number"}:
        return DOUBLE
    if kind in {"int", "integer"}:
        return INT64
    if kind in {"bool", "boolean"}:
        return BOOLEAN
    return STRING


def _varint(value: int) -> bytes:
    value &= (1 << 64) - 1
    out = bytearray()
    while True:
        byte = value & 0x7F
        value >>= 7
        if value:
            out.append(byte | 0x80)
        else:
            out.append(byte)
            return bytes(out)


def _key(field: int, wire: int) -> bytes:
    return _varint(field << 3 | wire)


def _length_delimited(field: int, data: bytes) -> bytes:
    return _key(field, 2) + _varint(len(data)) + data


def _encode_metric(metric: Metric) -> bytes:
    out = bytearray()
    if metric.name is not None:
        out += _length_delimited(1, metric.name.encode("utf-8"))
    if metric.alias is not None:
        out += _key(2, 0) + _varint(metric.alias)
    if metric.timestamp is not None:
        out += _key(3, 0) + _varint(metric.timestamp)
    out += _key(4, 0) + _varint(metric.datatype)
    value = metric.value
    if value is None or (isinstance(value, float) and value != value):
        return bytes(out + _key(7, 0) + _varint(1))
    if metric.datatype in _INT_TYPES:
        out += _key(10, 0) + _varint(int(value) & 0xFFFFFFFF)
    elif metric.datatype in _LONG_TYPES:
        out += _key(11, 0) + _varint(int(value))
    elif metric.datatype == 9:
        out += _key(12, 5) + struct.pack("<f", float(value))
    elif metric.datatype == DOUBLE:
        out += _key(13, 1) + struct.pack("<d", float(value))
    elif metric.datatype == BOOLEAN:
        out += _key(14, 0) + _varint(1 if value else 0)
    else:
        out += _length_delimited(15, str(value).encode("utf-8"))
    return bytes(out)


def encode_payload(metrics: list[Metric], seq: int | None, timestamp: int) -> bytes:
    out = bytearray(_key(1, 0) + _varint(timestamp))
    for metric in metrics:
        out += _length_delimited(2, _encode_metric(metric))
    if seq is not None:
        out += _key(3, 0) + _varint(seq)
    return bytes(out)


def _read_varint(data: bytes, position: int) -> tuple[int, int]:
    shift = result = 0
    while True:
        byte = data[position]
        position += 1
        result |= (byte & 0x7F) << shift
        if not byte & 0x80:
            return result, position
        shift += 7


def _fields(data: bytes) -> list[tuple[int, int, Any]]:
    position, found = 0, []
    while position < len(data):
        key, position = _read_varint(data, position)
        field, wire = key >> 3, key & 7
        value: Any
        if wire == 0:
            value, position = _read_varint(data, position)
        elif wire == 1:
            value, position = data[position : position + 8], position + 8
        elif wire == 2:
            length, position = _read_varint(data, position)
            value, position = data[position : position + length], position + length
        elif wire == 5:
            value, position = data[position : position + 4], position + 4
        else:
            raise ValueError(f"unsupported protobuf wire type {wire}")
        found.append((field, wire, value))
    return found


def _signed64(value: int) -> int:
    return value - (1 << 64) if value >= 1 << 63 else value


def decode_payload(data: bytes) -> tuple[int | None, list[Metric], int | None]:
    """(timestamp, metrics, seq) of a payload, such as an NCMD or DCMD that a host sends.

    Any client on the broker can send one, so every malformed payload raises ValueError.
    """
    try:
        return _decode_payload(data)
    except (TypeError, AttributeError, IndexError, struct.error) as error:
        raise ValueError(f"malformed Sparkplug payload: {error}") from error


def _decode_payload(data: bytes) -> tuple[int | None, list[Metric], int | None]:
    timestamp = seq = None
    metrics = []
    for field, _, raw in _fields(data):
        if field == 1:
            timestamp = raw
        elif field == 3:
            seq = raw
        elif field == 2:
            name = alias = stamp = None
            datatype, value = 0, None
            for metric_field, _, metric_raw in _fields(raw):
                if metric_field == 1:
                    name = metric_raw.decode("utf-8")
                elif metric_field == 2:
                    alias = metric_raw
                elif metric_field == 3:
                    stamp = metric_raw
                elif metric_field == 4:
                    datatype = metric_raw
                elif metric_field == 10:
                    value = metric_raw
                elif metric_field == 11:
                    value = _signed64(metric_raw) if datatype == INT64 else metric_raw
                elif metric_field == 12:
                    value = struct.unpack("<f", metric_raw)[0]
                elif metric_field == 13:
                    value = struct.unpack("<d", metric_raw)[0]
                elif metric_field == 14:
                    value = bool(metric_raw)
                elif metric_field == 15:
                    value = metric_raw.decode("utf-8")
            metrics.append(Metric(name, alias, datatype, value, stamp))
    return timestamp, metrics, seq


def topic(group: str, kind: str, edge_node: str, device: str | None = None) -> str:
    parts = [NAMESPACE, group, kind, edge_node] + ([device] if device else [])
    return "/".join(parts)


def state_topic(host: str) -> str:
    return f"{NAMESPACE}/STATE/{host}"
