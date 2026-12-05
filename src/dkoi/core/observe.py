import re
from dataclasses import dataclass, field
from typing import Any

from dkoi.core.expect import failure

_SEGMENT = re.compile(r"\.([A-Za-z_][\w-]*)|\[(\d+)\]|\['([^']*)'\]")


@dataclass(frozen=True)
class Observation:
    t: float
    payload: Any
    topic: str | None = None


@dataclass
class Observations:
    channels: dict[str, list[Observation]] = field(default_factory=dict)

    def record(self, channel: str, t: float, payload: Any, topic: str | None = None) -> None:
        self.channels.setdefault(channel, []).append(Observation(t, payload, topic))

    def between(self, channel: str, start: float, end: float) -> list[Observation]:
        return [item for item in self.channels.get(channel, []) if start <= item.t <= end]

    def clear(self) -> None:
        self.channels = {}


def json_path(document: Any, path: str) -> tuple[bool, Any]:
    """(found, value) for a path such as $.device, $.items[0].level or $['odd key']. A key without $ is $.KEY."""
    if not path.startswith("$"):
        path = "$." + path
    cursor, position = document, 1
    while position < len(path):
        match = _SEGMENT.match(path, position)
        if match is None:
            raise ValueError(f"unsupported JSONPath '{path}'")
        key, index, quoted = match.groups()
        if index is not None:
            if not isinstance(cursor, list) or int(index) >= len(cursor):
                return False, None
            cursor = cursor[int(index)]
        else:
            name = key if key is not None else quoted
            if not isinstance(cursor, dict) or name not in cursor:
                return False, None
            cursor = cursor[name]
        position = match.end()
    return True, cursor


def matches(payload: Any, match: dict[str, Any]) -> bool:
    for path, expected in match.items():
        found, value = json_path(payload, path)
        if not found or failure(expected, value) is not None:
            return False
    return True


def describe(match: dict[str, Any]) -> str:
    return (
        " and ".join(
            f"{path if path.startswith('$') else '$.' + path} == {expected!r}" for path, expected in match.items()
        )
        or "anything"
    )
