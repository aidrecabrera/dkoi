from typing import Any

from fastapi import APIRouter, Response

from dkoi.core.engine import Engine

PROMETHEUS_MEDIA_TYPE = "text/plain; version=0.0.4; charset=utf-8"


def build_metrics_router(engine: Engine) -> APIRouter:
    router = APIRouter()

    @router.get("/metrics", include_in_schema=False)
    async def get_metrics() -> Response:
        return Response(content=render_prometheus_metrics(engine), media_type=PROMETHEUS_MEDIA_TYPE)

    return router


def render_prometheus_metrics(engine: Engine) -> str:
    lines = [
        "# HELP dkoi_devices_total Number of simulated devices.",
        "# TYPE dkoi_devices_total gauge",
        f"dkoi_devices_total {len(engine.devices)}",
        "# HELP dkoi_simulation_elapsed_seconds Elapsed simulated time in seconds.",
        "# TYPE dkoi_simulation_elapsed_seconds gauge",
        f"dkoi_simulation_elapsed_seconds {engine.elapsed}",
        "# HELP dkoi_scenarios_total Number of loaded scenarios.",
        "# TYPE dkoi_scenarios_total gauge",
        f"dkoi_scenarios_total {len(engine.scenarios)}",
        "# HELP dkoi_device_interval_seconds Configured telemetry interval per simulated device.",
        "# TYPE dkoi_device_interval_seconds gauge",
    ]

    for device in sorted(engine.devices.values(), key=lambda item: item.id):
        lines.append(f'dkoi_device_interval_seconds{{device="{_label(device.id)}"}} {device.interval}')

    lines.extend(
        [
            "# HELP dkoi_device_controls_total Number of controls per simulated device.",
            "# TYPE dkoi_device_controls_total gauge",
        ]
    )
    for device in sorted(engine.devices.values(), key=lambda item: item.id):
        lines.append(f'dkoi_device_controls_total{{device="{_label(device.id)}"}} {len(device.controls)}')

    lines.extend(
        [
            "# HELP dkoi_device_telemetry_value Current numeric telemetry value.",
            "# TYPE dkoi_device_telemetry_value gauge",
        ]
    )
    for device in sorted(engine.devices.values(), key=lambda item: item.id) if engine.device_value_metrics else ():
        for field, value in sorted(device.state.items()):
            metric_value = _numeric_value(value)
            if metric_value is None:
                continue
            lines.append(
                f'dkoi_device_telemetry_value{{device="{_label(device.id)}",field="{_label(field)}"}} {metric_value}'
            )

    lines.extend(
        [
            "# HELP dkoi_device_alarm_active Current alarm active state.",
            "# TYPE dkoi_device_alarm_active gauge",
        ]
    )
    for device in sorted(engine.devices.values(), key=lambda item: item.id):
        for name, alarm in sorted(device.alarm_state.items()):
            active = 1 if alarm["active"] else 0
            severity = _label(str(alarm["severity"]))
            lines.append(
                f'dkoi_device_alarm_active{{device="{_label(device.id)}",alarm="{_label(name)}",severity="{severity}"}} {active}'
            )

    lines.extend(_runtime_metrics(engine))
    return "\n".join(lines) + "\n"


def _runtime_metrics(engine: Engine) -> list[str]:
    histogram = engine.tick_duration
    lines = [
        "# HELP dkoi_tick_duration_seconds Time that one engine tick takes.",
        "# TYPE dkoi_tick_duration_seconds histogram",
    ]
    for bound, count in zip(histogram.buckets, histogram.counts, strict=True):
        lines.append(f'dkoi_tick_duration_seconds_bucket{{le="{bound}"}} {count}')
    lines += [
        f'dkoi_tick_duration_seconds_bucket{{le="+Inf"}} {histogram.count}',
        f"dkoi_tick_duration_seconds_sum {histogram.total}",
        f"dkoi_tick_duration_seconds_count {histogram.count}",
        "# HELP dkoi_tick_lag_seconds Time that the last realtime tick ran after its deadline.",
        "# TYPE dkoi_tick_lag_seconds gauge",
        f"dkoi_tick_lag_seconds {engine.last_tick_lag}",
    ]
    stats = sorted(engine.bus.all_stats.items())
    for metric, kind, text, read in (
        ("dkoi_transport_messages_total", "counter", "Messages that a transport sent.", lambda s: s.messages),
        ("dkoi_transport_errors_total", "counter", "Failures of a transport.", lambda s: s.errors),
        ("dkoi_transport_dropped_total", "counter", "Tick events that a slow transport dropped.", lambda s: s.dropped),
        (
            "dkoi_transport_connected",
            "gauge",
            "1 when a transport is connected, 0 when it is down.",
            lambda s: None if s.connected is None else int(s.connected),
        ),
    ):
        lines += [f"# HELP {metric} {text}", f"# TYPE {metric} {kind}"]
        for name, item in stats:
            value = read(item)
            if value is not None:
                lines.append(f'{metric}{{transport="{_label(name)}"}} {value}')
    results = engine.scenario_assertion_results
    lines += [
        "# HELP dkoi_scenario_assertions_total Scenario assertions evaluated, by result.",
        "# TYPE dkoi_scenario_assertions_total counter",
        f'dkoi_scenario_assertions_total{{result="passed"}} {sum(r.passed for r in results)}',
        f'dkoi_scenario_assertions_total{{result="failed"}} {sum(not r.passed for r in results)}',
    ]
    return lines


def _numeric_value(value: Any) -> float | int | None:
    if isinstance(value, bool):
        return 1 if value else 0
    if isinstance(value, int | float):
        return value
    return None


def _label(value: str) -> str:
    return value.replace("\\", "\\\\").replace("\n", "\\n").replace('"', '\\"')
