from typing import Any

from dkoi.core.asyncapi import _control_messages, _telemetry_payload_schema, component_name
from dkoi.core.engine import Engine
from dkoi.shell.problems import PROBLEM_MEDIA_TYPE, PROBLEM_SCHEMA

_PROBLEM_REF = {"$ref": "#/components/schemas/Problem"}


def _problem_response(description: str) -> dict[str, Any]:
    return {"description": description, "content": {PROBLEM_MEDIA_TYPE: {"schema": _PROBLEM_REF}}}


def add_device_paths(schema: dict[str, Any], engine: Engine) -> dict[str, Any]:
    components = schema.setdefault("components", {}).setdefault("schemas", {})
    components["Problem"] = PROBLEM_SCHEMA
    control_messages = _control_messages(engine)
    paths = schema.setdefault("paths", {})
    for device_id, device in sorted(engine.devices.items()):
        name = f"{component_name(device_id)}Telemetry"
        components[name] = _telemetry_payload_schema(device)
        paths[f"/devices/{device_id}/telemetry"] = {
            "get": {
                "tags": ["devices"],
                "summary": f"Telemetry of {device_id}",
                "operationId": f"get{name}",
                "responses": {
                    "200": {
                        "description": "The fields of the device, with ts and seq.",
                        "content": {"application/json": {"schema": {"$ref": f"#/components/schemas/{name}"}}},
                    },
                    "503": _problem_response("The device is in a scenario dropout."),
                },
            }
        }
        for control in sorted(device.controls):
            message = control_messages[f"{component_name(device_id)}{component_name(control)}Control"]
            body = f"{component_name(device_id)}{component_name(control)}Body"
            components[body] = message["payload"]
            paths[f"/devices/{device_id}/controls/{control}"] = {
                "post": {
                    "tags": ["controls"],
                    "summary": f"Write {control} of {device_id}",
                    "operationId": f"post{body.removesuffix('Body')}",
                    "requestBody": {
                        "required": True,
                        "content": {"application/json": {"schema": {"$ref": f"#/components/schemas/{body}"}}},
                    },
                    "responses": {
                        "200": {"description": "The write took effect."},
                        "400": _problem_response("A check refused the value."),
                        "503": _problem_response("The device is in a scenario dropout."),
                    },
                }
            }
    return schema
