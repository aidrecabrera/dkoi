from collections.abc import Collection
from typing import Any

from dkoi.core.device import Device
from dkoi.core.engine import Engine


def render_influx_line_protocol(
    engine: Engine, *, measurement: str = "dkoi_telemetry", device_ids: Collection[str] | None = None
) -> str:
    """One line per device; device_ids limits the lines to the devices that publish at a tick."""
    lines = []
    for device in sorted(engine.devices.values(), key=lambda item: item.id):
        if device_ids is not None and device.id not in device_ids:
            continue
        line = _device_line(device, measurement)
        if line:
            lines.append(line)
    return "\n".join(lines) + ("\n" if lines else "")


def _device_line(device: Device, measurement: str) -> str | None:
    tags = {
        "device": device.id,
        "kind": device.kind,
        "site": device.site,
        "area": device.area,
        "line": device.line,
    }
    tag_text = ",".join(
        f"{_escape_key(name)}={_escape_key(value)}" for name, value in tags.items() if value is not None and value != ""
    )
    field_text = ",".join(
        f"{_escape_key(name)}={formatted}"
        for name, value in sorted(device.state.items())
        if (formatted := _format_field_value(_as_declared(device, name, value))) is not None
    )
    if not field_text:
        return None

    series = _escape_key(measurement)
    if tag_text:
        series = f"{series},{tag_text}"
    timestamp_ns = int(device.last_tick_time * 1_000_000_000)
    return f"{series} {field_text} {timestamp_ns}"


def _as_declared(device: Device, name: str, value: Any) -> Any:
    # InfluxDB rejects a field whose type changes, so a float field that holds
    # a whole number, such as `initial: 10`, is still written as a float.
    config = device.telemetry.get(name)
    if (
        config
        and config.type.lower() in {"float", "double", "number"}
        and isinstance(value, int)
        and not isinstance(value, bool)
    ):
        return float(value)
    return value


def _format_field_value(value: Any) -> str | None:
    if value is None:
        return None
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, int):
        return f"{value}i"
    if isinstance(value, float):
        return repr(value)
    text = str(value).replace("\\", "\\\\").replace('"', '\\"')
    return f'"{text}"'


def _escape_key(value: str) -> str:
    return value.replace("\\", "\\\\").replace(" ", "\\ ").replace(",", "\\,").replace("=", "\\=")
