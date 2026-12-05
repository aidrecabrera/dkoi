from typing import Any


def render_mqtt_topic_template(
    template: str,
    *,
    prefix: str,
    device: Any | None,
    device_id: str,
) -> str:
    values = {
        "prefix": prefix,
        "device": device_id,
        "device_id": device_id,
        "kind": getattr(device, "kind", None) or "unknown",
        "site": getattr(device, "site", None) or "default",
        "area": getattr(device, "area", None) or "default",
        "line": getattr(device, "line", None) or "default",
    }
    rendered = template.format(**values)
    return "/".join(part for part in rendered.split("/") if part)
