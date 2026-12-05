from dataclasses import dataclass, field, replace
import json
from pathlib import Path
import re
from typing import Any
import csv
import difflib
import math

import yaml

from pydantic import ValidationError

from dkoi.core.compose import expand_scenario
from dkoi.core.clock import is_whole_ticks, seconds_to_ticks
from dkoi.core.engine import Engine, find_project_file, schema_files, read_yaml_mapping, resolve_device_resource_paths
from dkoi.core.formula import (
    formula_order,
    formula_prev_references,
    formula_state_references,
    compile_formula,
)
from dkoi.core.generators import generator_names, generator_parameters
from dkoi.core.writable import writable_attributes
from dkoi.core.blocks import BLOCKS
from dkoi.core.expect import is_operator_map, operator_problems
from dkoi.core.modbus import allocate, lock_path, read_lock
from dkoi.core.plugins import default_registry
from dkoi.core.versions import device_deprecations
from dkoi.core.profiles import apply_profile_defaults
from dkoi.core.schema import ControlConfig, DeviceConfig, ProjectConfig, ScenarioConfig, parse_duration_seconds

_ALARM_CONDITION_RE = re.compile(r"^\s*(?P<field>[A-Za-z_][\w]*)\s*(?P<op>>=|<=|==|!=|>|<)\s*(?P<value>.+?)\s*$")


@dataclass(frozen=True)
class ValidationIssue:
    path: Path
    location: str
    message: str
    unreached_state_of: str | None = None
    line: int | None = None
    column: int | None = None

    def format(self) -> str:
        where = f"{self.path}:{self.line}:{self.column}" if self.line is not None else f"{self.path}"
        return f"{where}:{self.location}: {self.message}"


@dataclass
class ValidationResult:
    devices: list[DeviceConfig] = field(default_factory=list)
    scenarios: list[ScenarioConfig] = field(default_factory=list)
    issues: list[ValidationIssue] = field(default_factory=list)
    # Problems in files that still load and run. They fail validation only in strict mode,
    # so a file that still loads keeps passing a standard `dkoi validate`.
    warnings: list[ValidationIssue] = field(default_factory=list)
    project: ProjectConfig | None = None
    sources: dict[int, Path] = field(default_factory=dict)

    @property
    def ok(self) -> bool:
        return not self.issues

    def passes(self, *, strict: bool) -> bool:
        return self.ok and not (strict and self.warnings)


def validate_path(path: Path, profile: str | None = None) -> ValidationResult:
    """Validate a project, a project file, a device folder or one file.

    profile validates a project as if profiles.active named it. Each issue in a YAML file carries the
    line and column of its location.
    """
    result = _validate_path(path, profile)
    nodes: dict[Path, Any] = {}
    result.issues = [_with_position(issue, nodes) for issue in result.issues]
    result.warnings = [_with_position(issue, nodes) for issue in result.warnings]
    return result


def _with_position(issue: ValidationIssue, nodes: dict[Path, Any]) -> ValidationIssue:
    if issue.line is not None or issue.path.suffix not in (".yaml", ".yml") or not issue.path.is_file():
        return issue
    if issue.path not in nodes:
        try:
            nodes[issue.path] = yaml.compose(issue.path.read_text(encoding="utf-8"))
        except (OSError, yaml.YAMLError):
            nodes[issue.path] = None
    position = yaml_position(nodes[issue.path], issue.location)
    return issue if position is None else replace(issue, line=position[0], column=position[1])


def yaml_position(root: Any, location: str) -> tuple[int, int] | None:
    """The 1-based line and column of a dotted location, such as telemetry.flow.generator or
    assertions.0.at, or of the deepest part of it that the file holds."""
    if root is None:
        return None
    node, mark = root, root.start_mark
    for part in location.split("."):
        if isinstance(node, yaml.MappingNode):
            match = next(((key, value) for key, value in node.value if key.value == part), None)
            if match is None:
                break
            mark, node = match[0].start_mark, match[1]
        elif isinstance(node, yaml.SequenceNode) and part.isdigit() and int(part) < len(node.value):
            node = node.value[int(part)]
            mark = node.start_mark
        else:
            break
    return mark.line + 1, mark.column + 1


def _validate_path(path: Path, profile: str | None = None) -> ValidationResult:
    if path.is_file():
        return _validate_file(path, profile)
    if not path.is_dir():
        return ValidationResult(issues=[ValidationIssue(path, "path", "not a file or directory")])

    project_file = find_project_file(path)
    if project_file:
        return _validate_project_file(project_file, profile)
    result = _validate_device_dir(path)
    if result.ok:
        _validate_modbus_map(path, result)
    return result


def _validate_file(path: Path, profile: str | None = None) -> ValidationResult:
    try:
        raw = read_yaml_mapping(path)
    except (OSError, ValueError) as exc:
        return ValidationResult(issues=[ValidationIssue(path, "yaml", str(exc))])

    if raw.get("schema") == "dkoi.project/v1":
        return _validate_project_file(path, profile)
    if raw.get("schema") == "dkoi.scenario/v1":
        result = ValidationResult()
        scenario = _parse_scenario(path, raw, result, _sibling_scenarios(path))
        if scenario:
            result.scenarios.append(scenario)
        return result

    result = ValidationResult()
    device = _parse_device(path, resolve_device_resource_paths(raw, path.parent), result)
    if device:
        result.devices.append(device)
        _validate_device_semantics(path, device, result)
        _validate_sampling(path, device, device.interval, result)
    return result


def _validate_project_file(path: Path, profile: str | None = None) -> ValidationResult:
    result = ValidationResult()
    try:
        raw = read_yaml_mapping(path)
        if profile is not None:
            raw["profiles"] = {**(raw.get("profiles") or {}), "active": profile}
        raw = apply_profile_defaults(raw)
        result.project = ProjectConfig(**raw)
        result.sources[id(result.project)] = path
    except (OSError, ValueError, ValidationError) as exc:
        _add_model_errors(result, path, exc)
        return result

    device_dir = (path.parent / result.project.devices.path).resolve()
    if not device_dir.is_dir():
        result.issues.append(ValidationIssue(device_dir, "devices.path", "device schema directory does not exist"))
        return result

    tick = result.project.runtime.tick
    device_result = _validate_device_dir(device_dir, result.project.runtime.tick)
    result.devices.extend(device_result.devices)
    result.sources |= device_result.sources
    result.issues.extend(device_result.issues)
    result.warnings.extend(device_result.warnings)
    # the engine renames each device to ID_0001, ID_0002 and so on when scale > 1
    scale = result.project.runtime.scale
    device_index = (
        {f"{device.device}_{i:04d}": device for device in result.devices for i in range(1, scale + 1)}
        if scale > 1
        else {device.device: device for device in result.devices}
    )

    scenario_dir = (path.parent / result.project.scenarios.path).resolve()
    if scenario_dir.is_dir():
        scenario_result = _validate_scenario_dir(scenario_dir, device_index, tick)
        result.scenarios.extend(scenario_result.scenarios)
        result.sources |= scenario_result.sources
        result.issues.extend(scenario_result.issues)
        result.warnings.extend(scenario_result.warnings)
    elif result.project.scenarios.default:
        result.issues.append(ValidationIssue(scenario_dir, "scenarios.path", "scenario directory does not exist"))

    written = _scenario_written_states(result.scenarios)
    result.warnings = [w for w in result.warnings if w.unreached_state_of not in written]

    if result.project.scenarios.default and result.project.scenarios.default not in {
        scenario.name for scenario in result.scenarios
    }:
        result.issues.append(
            ValidationIssue(path, "scenarios.default", f"unknown scenario '{result.project.scenarios.default}'")
        )
    if result.ok:
        _validate_modbus_map(path, result)
    return result


def _validate_device_dir(path: Path, tick: float | None = None) -> ValidationResult:
    """Validate every device file in a folder.

    tick is the project's runtime.tick. Without a project the engine ticks every device
    at the shortest device interval, so the sampling check uses that.
    """
    result = ValidationResult()
    seen: dict[str, Path] = {}
    parsed: list[tuple[Path, DeviceConfig]] = []

    for file_path in _schema_files(path, result):
        try:
            raw = read_yaml_mapping(file_path)
        except (OSError, ValueError) as exc:
            result.issues.append(ValidationIssue(file_path, "yaml", str(exc)))
            continue

        if raw.get("schema") == "dkoi.project/v1":
            continue

        device = _parse_device(file_path, resolve_device_resource_paths(raw, file_path.parent), result)
        if not device:
            continue

        if device.device in seen:
            result.issues.append(
                ValidationIssue(
                    file_path, "device", f"duplicate device id '{device.device}' also defined in {seen[device.device]}"
                )
            )
        else:
            seen[device.device] = file_path
        result.devices.append(device)
        parsed.append((file_path, device))
        _validate_device_semantics(file_path, device, result)

    sample_interval = tick if tick is not None else min((d.interval for _, d in parsed), default=None)
    if sample_interval is not None:
        for file_path, device in parsed:
            _validate_sampling(file_path, device, sample_interval, result)
    return result


def _validate_sampling(path: Path, device: DeviceConfig, tick: float, result: ValidationResult) -> None:
    """Warn about a periodic signal faster than half the tick rate, which the tick samples as an alias.

    Also warn when the device interval, its publication period, is not a whole number of ticks.
    """
    if not is_whole_ticks(device.interval, tick) or device.interval < tick:
        ticks = max(1, seconds_to_ticks(device.interval, tick))
        result.warnings.append(
            ValidationIssue(
                path,
                "interval",
                f"interval {device.interval:g}s is not a whole number of {tick:g}s ticks; "
                f"the device publishes every {ticks} tick(s) ({ticks * tick:g}s)",
            )
        )
    for reserved in ("ts", "seq"):
        if reserved in device.telemetry:
            result.warnings.append(
                ValidationIssue(
                    path, f"telemetry.{reserved}", f"'{reserved}' is a payload field; rename the telemetry field"
                )
            )
    _validate_tick_dependent_parameters(path, device, tick, result)
    limit = 1 / (2 * tick)
    for name, config in device.telemetry.items():
        extra = config.model_extra or {}
        frequency: float | None = None
        location = f"telemetry.{name}"
        try:
            if config.generator == "sine_wave" and "frequency" in extra:
                frequency, location = float(extra["frequency"]), f"{location}.frequency"
            elif config.generator in {"sawtooth", "square_wave"} and "period" in extra:
                period = parse_duration_seconds(extra["period"])
                frequency, location = (1 / period if period > 0 else None), f"{location}.period"
        except (TypeError, ValueError):
            continue
        if frequency is not None and frequency > limit + 1e-12:
            result.warnings.append(
                ValidationIssue(
                    path,
                    location,
                    f"frequency {frequency:g} Hz exceeds the {limit:g} Hz Nyquist limit of tick {tick:g} s; "
                    "the samples show an alias, not the signal",
                )
            )


def _schema_files(folder: Path, result: ValidationResult) -> list[Path]:
    """The *.yaml files of the folder, and each *.yml file that declares a dkoi schema."""
    found = []
    for schema in ("dkoi.device/v1", "dkoi.scenario/v1"):
        try:
            found += schema_files(folder, schema)
        except ValueError as exc:
            result.issues.append(ValidationIssue(folder, "files", str(exc)))
            return sorted(folder.glob("*.yaml"))
    return sorted(set(found))


def _parse_device(path: Path, raw: dict[str, Any], result: ValidationResult) -> DeviceConfig | None:
    try:
        device = DeviceConfig(**raw)
        result.sources[id(device)] = path
        return device
    except ValidationError as exc:
        _add_model_errors(result, path, exc)
        return None


def _validate_scenario_dir(path: Path, devices: dict[str, DeviceConfig], tick: float | None = None) -> ValidationResult:
    result = ValidationResult()
    seen: dict[str, Path] = {}

    files: list[tuple[Path, dict[str, Any]]] = []
    for file_path in _schema_files(path, result):
        try:
            raw = read_yaml_mapping(file_path)
        except (OSError, ValueError) as exc:
            result.issues.append(ValidationIssue(file_path, "yaml", str(exc)))
            continue
        if raw.get("schema") == "dkoi.scenario/v1":
            files.append((file_path, raw))
    library = {str(raw.get("name")): raw for _, raw in files}

    for file_path, raw in files:
        scenario = _parse_scenario(file_path, raw, result, library)
        if not scenario:
            continue

        if scenario.name in seen:
            result.issues.append(
                ValidationIssue(
                    file_path,
                    "name",
                    f"duplicate scenario name '{scenario.name}' also defined in {seen[scenario.name]}",
                )
            )
        else:
            seen[scenario.name] = file_path
        result.scenarios.append(scenario)
        _validate_scenario_semantics(file_path, scenario, devices, result)
        _validate_steps_after_last_assertion(file_path, scenario, result)
        if tick is not None:
            _validate_scenario_tick_alignment(file_path, scenario, tick, result)

    return result


def _sibling_scenarios(path: Path) -> dict[str, dict[str, Any]]:
    library = {}
    try:
        siblings = schema_files(path.parent, "dkoi.scenario/v1")
    except ValueError:
        siblings = []
    for sibling in siblings:
        try:
            raw = read_yaml_mapping(sibling)
        except (OSError, ValueError):
            continue
        if raw.get("schema") == "dkoi.scenario/v1":
            library[str(raw.get("name"))] = raw
    return library


def _parse_scenario(
    path: Path, raw: dict[str, Any], result: ValidationResult, library: dict[str, dict[str, Any]]
) -> ScenarioConfig | None:
    try:
        expanded = expand_scenario(raw, library)
    except ValueError as exc:
        result.issues.append(ValidationIssue(path, "include" if "include" in str(exc) else "params", str(exc)))
        return None
    try:
        scenario = ScenarioConfig(**expanded)
        result.sources[id(scenario)] = path
        return scenario
    except ValidationError as exc:
        _add_model_errors(result, path, exc)
        return None


def _add_model_errors(result: ValidationResult, path: Path, exc: Exception) -> None:
    if isinstance(exc, ValidationError):
        for error in exc.errors():
            location = ".".join(str(part) for part in error["loc"]) or "schema"
            result.issues.append(ValidationIssue(path, location, str(error["msg"])))
        return

    result.issues.append(ValidationIssue(path, "schema", str(exc)))


def _validate_device_semantics(path: Path, device: DeviceConfig, result: ValidationResult) -> None:
    errors_before = len(result.issues)
    _check_device_semantics(path, device, result)
    if len(result.issues) == errors_before:
        _dry_load(path, device, result)


def _check_device_semantics(path: Path, device: DeviceConfig, result: ValidationResult) -> None:
    known_generators = generator_names()

    for name, generator in device.telemetry.items():
        if generator.generator not in known_generators:
            result.issues.append(
                ValidationIssue(path, f"telemetry.{name}.generator", f"unknown generator '{generator.generator}'")
            )
        else:
            _validate_generator_parameters(path, f"telemetry.{name}", generator, result)
        if generator.generator == "state_machine":
            _validate_state_machine(path, f"telemetry.{name}", generator.model_extra or {}, result)
            _validate_state_reachability(path, name, generator, device, result)
        if generator.generator == "formula":
            _validate_formula(path, f"telemetry.{name}", generator.model_extra or {}, set(device.telemetry), result)
        if generator.generator == "replay_csv":
            _validate_replay_csv(path, f"telemetry.{name}", generator.model_extra or {}, result)
        if generator.generator == "replay_jsonl":
            _validate_replay_jsonl(path, f"telemetry.{name}", generator.model_extra or {}, result)

    for name, control in device.controls.items():
        _validate_control(path, f"controls.{name}", control, device, result)

    for name, alarm in device.alarms.items():
        _validate_alarm(path, f"alarms.{name}.condition", alarm.condition, set(device.telemetry), result)
        _validate_alarm_operand(path, f"alarms.{name}.condition", alarm.condition, device, result)

    _validate_formula_cycles(path, device, result)

    for location, deprecation in device_deprecations(device):
        result.warnings.append(ValidationIssue(path, location, deprecation.message()))

    for name, signal in device.telemetry.items():
        _validate_modbus_binding(path, f"telemetry.{name}", "telemetry", signal.type, signal.bindings, result)
    for name, control in device.controls.items():
        _validate_modbus_binding(path, f"controls.{name}", "control", control.type, control.bindings, result)


_MODBUS_READ_TABLES = {"input", "discrete", "input_register", "discrete_input"}


def _validate_modbus_binding(
    path: Path, location: str, kind: str, type_name: str, bindings: Any, result: ValidationResult
) -> None:
    """A table of the wrong direction drops the field from the map, so it is an error; the rest are warnings."""
    binding = bindings.modbus if bindings else None
    lowered = type_name.lower()
    if binding is None:
        if lowered == "double":
            result.warnings.append(
                ValidationIssue(
                    path,
                    location,
                    "a double is served over Modbus as float32; set bindings.modbus.type: float64 to keep its precision",
                )
            )
        return
    where = f"{location}.bindings.modbus"
    if binding.table and (binding.table in _MODBUS_READ_TABLES) != (kind == "telemetry"):
        expected = "input or discrete" if kind == "telemetry" else "holding or coil"
        result.issues.append(ValidationIssue(path, f"{where}.table", f"a {kind} is served from the {expected} table"))
    bit_table = binding.table in {"discrete", "coil", "discrete_input"} or (
        not binding.table and lowered in {"bool", "boolean"}
    )
    if bit_table and binding.type:
        result.warnings.append(ValidationIssue(path, f"{where}.type", "a bit table serves one bit; type is ignored"))
    if not bit_table and not binding.type and lowered not in _NUMERIC_FIELD_TYPES:
        result.warnings.append(
            ValidationIssue(path, where, f"a {type_name} field is not served over Modbus without bindings.modbus.type")
        )


def _validate_modbus_map(path: Path, result: ValidationResult) -> None:
    """Pinned addresses that overlap leave one field unserved, so they are errors."""
    engine = Engine()
    try:
        engine.load_path(path)
        lock = read_lock(lock_path(engine))
    except (OSError, ValueError, KeyError, TypeError) as exc:
        result.issues.append(ValidationIssue(path, "modbus", str(exc)))
        return
    for problem in allocate(engine, lock).problems:
        result.issues.append(ValidationIssue(path, "modbus", problem))
    if engine.modbus_settings.units != "per_device":
        for device in result.devices:
            bindings = [(n, c.bindings) for n, c in device.telemetry.items()]
            bindings += [(n, c.bindings) for n, c in device.controls.items()]
            for name, config_bindings in bindings:
                binding = config_bindings.modbus if config_bindings else None
                if binding is not None and binding.unit is not None:
                    result.warnings.append(
                        ValidationIssue(
                            path,
                            f"{device.device}.{name}.bindings.modbus.unit",
                            "unit applies only with transports.modbus.units: per_device",
                        )
                    )


def _validate_alarm(
    path: Path,
    location: str,
    condition: str,
    telemetry_names: set[str],
    result: ValidationResult,
) -> None:
    match = _ALARM_CONDITION_RE.match(condition)
    if not match:
        result.issues.append(ValidationIssue(path, location, "unsupported alarm condition"))
        return
    field = match.group("field")
    if field not in telemetry_names:
        result.issues.append(ValidationIssue(path, location, f"unknown telemetry target '{field}'"))


def _validate_scenario_semantics(
    path: Path,
    scenario: ScenarioConfig,
    devices: dict[str, DeviceConfig],
    result: ValidationResult,
) -> None:
    for index, step in enumerate(scenario.timeline):
        for target in step.set_values:
            _validate_scenario_target(path, f"timeline.{index}.set.{target}", target, devices, result)
        if step.ramp is not None:
            for target in step.ramp.target_values():
                _validate_scenario_target(path, f"timeline.{index}.ramp.{target}", target, devices, result)
        for target in step.spike:
            _validate_scenario_target(path, f"timeline.{index}.spike.{target}", target, devices, result)
        if step.fault is not None:
            if step.fault.device not in devices:
                result.issues.append(
                    ValidationIssue(path, f"timeline.{index}.fault.device", f"unknown device '{step.fault.device}'")
                )
            elif step.fault.field and step.fault.field not in devices[step.fault.device].telemetry:
                result.issues.append(
                    ValidationIssue(
                        path, f"timeline.{index}.fault.field", f"unknown telemetry field '{step.fault.field}'"
                    )
                )
        if step.dropout is not None and step.dropout.device not in devices:
            result.issues.append(
                ValidationIssue(path, f"timeline.{index}.dropout.device", f"unknown device '{step.dropout.device}'")
            )

    for name, channel in scenario.observe.items():
        for source in ("modbus_writes", "opcua_writes"):
            device_id = (getattr(channel, source) or {}).get("device")
            if device_id is not None and device_id not in devices:
                result.issues.append(
                    ValidationIssue(path, f"observe.{name}.{source}.device", f"unknown device '{device_id}'")
                )
    for index, assertion in enumerate(scenario.assertions):
        alarm = assertion.anchor_alarm
        if alarm is not None:
            device_id, _, alarm_name = alarm.partition(".")
            if device_id not in devices or alarm_name not in devices[device_id].alarms:
                result.issues.append(ValidationIssue(path, f"assertions.{index}.after", f"unknown alarm '{alarm}'"))
        for target, expected in assertion.expect.items():
            location = f"assertions.{index}.expect.{target}"
            if is_operator_map(expected):
                for problem in operator_problems(expected):
                    result.issues.append(ValidationIssue(path, location, problem))
            device_id, _, device_target = target.partition(".")
            if device_target.startswith("alarms.") and device_id in devices:
                alarm = device_target.split(".")[1]
                if alarm not in devices[device_id].alarms:
                    result.issues.append(ValidationIssue(path, location, f"unknown alarm '{alarm}'"))
                continue
            _validate_scenario_target(path, location, target, devices, result, write=False)


def _validate_scenario_tick_alignment(
    path: Path, scenario: ScenarioConfig, tick: float, result: ValidationResult
) -> None:
    times: list[tuple[str, float]] = []
    for index, step in enumerate(scenario.timeline):
        times.append((f"timeline.{index}.at", step.at))
        if step.ramp is not None:
            times.append((f"timeline.{index}.ramp.over", step.ramp.over))
        for target, spike in step.spike.items():
            times.append((f"timeline.{index}.spike.{target}.duration", spike.duration))
        if step.dropout is not None:
            times.append((f"timeline.{index}.dropout.duration", step.dropout.duration))
    for index, assertion in enumerate(scenario.assertions):
        if assertion.at is not None:
            times.append((f"assertions.{index}.at", assertion.at))
        for offset, seconds in enumerate(assertion.during or []):
            times.append((f"assertions.{index}.during.{offset}", seconds))
        if assertion.within is not None:
            times.append((f"assertions.{index}.within", assertion.within))

    for location, seconds in times:
        if not is_whole_ticks(seconds, tick):
            rounded = seconds_to_ticks(seconds, tick)
            result.warnings.append(
                ValidationIssue(
                    path,
                    location,
                    f"{seconds:g}s is not a whole number of {tick:g}s ticks; it runs at tick {rounded} "
                    f"({rounded * tick:g}s)",
                )
            )


def _validate_scenario_target(
    path: Path,
    location: str,
    target: str,
    devices: dict[str, DeviceConfig],
    result: ValidationResult,
    *,
    write: bool = True,
) -> None:
    device_id, separator, device_target = target.partition(".")
    if not separator:
        result.issues.append(ValidationIssue(path, location, "target must include device id and field"))
        return
    device = devices.get(device_id)
    if device is None:
        result.issues.append(ValidationIssue(path, location, f"unknown device '{device_id}'"))
        return
    _validate_target_path(path, location, device_target, device, result, write=write)


_NUMERIC_FIELD_TYPES = {"float", "double", "number", "int", "integer"}


def _validate_generator_parameters(path: Path, location: str, generator: Any, result: ValidationResult) -> None:
    """A missing required parameter stops the load, so it is an error; an unknown one is ignored, so a warning."""
    generator_type = default_registry().generator_types[generator.generator]
    required, optional = generator_parameters(generator_type)
    given = set(generator.model_extra or {})
    known = required | optional
    for name in sorted(given - known):
        hint = difflib.get_close_matches(name, sorted(known), n=1)
        suggestion = f" (did you mean {hint[0]}?)" if hint else ""
        result.warnings.append(
            ValidationIssue(path, f"{location}.{name}", f"unknown parameter of {generator.generator}{suggestion}")
        )
    for name in sorted(required - given):
        result.issues.append(ValidationIssue(path, f"{location}.{name}", f"required by {generator.generator}"))
    for group in getattr(generator_type, "required_one_of", ()):
        present = [name for name in group if name in given]
        if not present:
            result.issues.append(
                ValidationIssue(path, location, f"{generator.generator} needs one of {', '.join(group)}")
            )
        elif len(present) > 1:
            result.issues.append(
                ValidationIssue(path, location, f"{generator.generator} takes only one of {', '.join(present)}")
            )


def _validate_tick_dependent_parameters(
    path: Path, device: DeviceConfig, tick: float, result: ValidationResult
) -> None:
    if math.isclose(tick, 1.0):
        return
    replacements = {"state_machine": ("transitions", "rates"), "random_walk": ("step", "sigma")}
    for name, config in device.telemetry.items():
        old_new = replacements.get(config.generator)
        if old_new and old_new[0] in (config.model_extra or {}):
            result.warnings.append(
                ValidationIssue(
                    path,
                    f"telemetry.{name}.{old_new[0]}",
                    f"{old_new[0]} acts per tick, so its statistics change with the {tick:g}s tick; "
                    f"use {old_new[1]}, which is per second",
                )
            )


def _dry_load(path: Path, device: DeviceConfig, result: ValidationResult) -> None:
    """Build the device as the engine does, so a file that validates also loads."""
    from dkoi.core.device import Device  # the device module imports the engine stack

    try:
        Device(device.model_copy(deep=True))
    except Exception as exc:  # any load error is a validation error, whatever raised it
        result.issues.append(ValidationIssue(path, "device", f"does not load: {type(exc).__name__}: {exc}"))


def _validate_state_reachability(
    path: Path, name: str, generator: Any, device: DeviceConfig, result: ValidationResult
) -> None:
    """Warn about states that no transition and no control can enter.

    A state that the machine never leaves is not reported: a latched FAULT is a common, deliberate model.
    """
    extra = generator.model_extra or {}
    states = extra.get("states")
    transitions = extra.get("transitions")
    if not isinstance(states, list) or not states or not isinstance(transitions, dict):
        return
    start = generator.initial if generator.initial in states else states[0]
    writable = _writable_states(device, name)
    reached, frontier = {start, *writable}, [start, *writable]
    while frontier:
        mapping = transitions.get(frontier.pop())
        for target, probability in (mapping or {}).items() if isinstance(mapping, dict) else ():
            if target in states and target not in reached and isinstance(probability, int | float) and probability > 0:
                reached.add(target)
                frontier.append(target)
    for state in states:
        if state not in reached:
            result.warnings.append(
                ValidationIssue(
                    path,
                    f"telemetry.{name}.states",
                    f"state '{state}' is never reached",
                    unreached_state_of=f"{device.device}.{name}={state}",
                )
            )


def _writable_states(device: DeviceConfig, field: str) -> set[str]:
    states: set[str] = set()
    for control in device.controls.values():
        targets = ([control.targets] if control.targets else []) + list(control.effects or {})
        for target in targets:
            if target.partition(".")[0] != field:
                continue
            effect = (control.effects or {}).get(target)
            if effect is not None and effect != "$value":
                states.add(str(effect))
            elif control.allowed:
                states.update(control.allowed)
            else:
                states.add("*")
    if "*" in states:
        extra = device.telemetry[field].model_extra or {}
        return {str(s) for s in extra.get("states", [])}
    return states


def _scenario_written_states(scenarios: list[ScenarioConfig]) -> set[str]:
    written = set()
    for scenario in scenarios:
        for step in scenario.timeline:
            pairs = list(step.set_values.items()) + [(target, spike.value) for target, spike in step.spike.items()]
            for target, value in pairs:
                device_field = target.removesuffix(".current")
                written.add(f"{device_field}={value}")
    return written


def _validate_alarm_operand(
    path: Path, location: str, condition: str, device: DeviceConfig, result: ValidationResult
) -> None:
    match = _ALARM_CONDITION_RE.match(condition)
    if not match or match.group("op") in {"==", "!="}:
        return
    field = device.telemetry.get(match.group("field"))
    if field is not None and field.type.lower() not in _NUMERIC_FIELD_TYPES:
        result.warnings.append(
            ValidationIssue(
                path,
                location,
                f"'{match.group('op')}' compares a {field.type} field; the alarm is never active",
            )
        )


def _validate_steps_after_last_assertion(path: Path, scenario: ScenarioConfig, result: ValidationResult) -> None:
    if not scenario.assertions:
        return
    last = max(assertion.window[1] for assertion in scenario.assertions)
    for index, step in enumerate(scenario.timeline):
        if step.at > last:
            result.warnings.append(
                ValidationIssue(
                    path,
                    f"timeline.{index}.at",
                    f"the step at {step.at:g}s comes after the last assertion at {last:g}s, so no assertion checks it",
                )
            )


def _validate_state_machine(path: Path, location: str, extra: dict[str, Any], result: ValidationResult) -> None:
    transitions = extra.get("transitions")
    if not isinstance(transitions, dict):
        return

    for state, mapping in transitions.items():
        if not isinstance(mapping, dict):
            result.issues.append(
                ValidationIssue(path, f"{location}.transitions.{state}", "transition map must be an object")
            )
            continue

        total = 0.0
        for probability in mapping.values():
            if not isinstance(probability, int | float):
                result.issues.append(
                    ValidationIssue(path, f"{location}.transitions.{state}", "transition probabilities must be numeric")
                )
                continue
            total += float(probability)
        if total > 1.0:
            result.issues.append(
                ValidationIssue(
                    path, f"{location}.transitions.{state}", "transition probabilities must sum to 1.0 or less"
                )
            )


def _validate_formula(
    path: Path,
    location: str,
    extra: dict[str, Any],
    telemetry_names: set[str],
    result: ValidationResult,
) -> None:
    expression = extra.get("expression")
    if not isinstance(expression, str):
        result.issues.append(ValidationIssue(path, f"{location}.expression", "formula requires an expression"))
        return
    try:
        compile_formula(expression)
    except ValueError as exc:
        result.issues.append(ValidationIssue(path, f"{location}.expression", str(exc)))
        return

    for reference in formula_state_references(expression):
        _validate_formula_reference(path, f"{location}.expression", reference, telemetry_names, result)

    inputs = extra.get("inputs", {})
    if inputs is not None and not isinstance(inputs, dict):
        result.issues.append(ValidationIssue(path, f"{location}.inputs", "formula inputs must be an object"))
        return
    if isinstance(inputs, dict):
        for name, value in inputs.items():
            for reference in formula_state_references(value):
                _validate_formula_reference(path, f"{location}.inputs.{name}", reference, telemetry_names, result)


def _validate_formula_cycles(path: Path, device: DeviceConfig, result: ValidationResult) -> None:
    """Formulas and blocks run in dependency order. A cycle of formulas without $prev runs in declaration
    order, so a warning; a cycle through a block is an error, as no older file holds one."""
    sources: dict[str, list[Any]] = {}
    for name, signal in device.telemetry.items():
        extra = signal.model_extra or {}
        if signal.generator == "formula":
            sources[name] = [extra.get("expression"), *(extra.get("inputs") or {}).values()]
        elif signal.generator in BLOCKS:
            sources[name] = [extra.get(key) for key in BLOCKS[signal.generator].sources]
    dependencies = {}
    for name, values in sources.items():
        references = {ref for value in values for ref in formula_state_references(value)}
        for reference in sorted(references):
            if device.telemetry[name].generator in BLOCKS and reference.partition(".")[0] not in device.telemetry:
                result.issues.append(ValidationIssue(path, f"telemetry.{name}", f"unknown reference '$.{reference}'"))
        dependencies[name] = {ref.partition(".")[0] for ref in references} & set(sources)
        for value in values:
            for reference in formula_prev_references(value):
                if reference not in device.telemetry:
                    result.issues.append(
                        ValidationIssue(path, f"telemetry.{name}", f"unknown formula reference '$prev.{reference}'")
                    )
    for cycle in formula_order(dependencies)[1]:
        through_block = any(device.telemetry[name].generator in BLOCKS for name in cycle)
        kind = "algebraic loop" if through_block else "formula cycle"
        issue = ValidationIssue(
            path,
            f"telemetry.{cycle[0]}",
            f"{kind}: {' -> '.join(cycle)}; use $prev.FIELD for one of them to read the tick before",
        )
        (result.issues if through_block else result.warnings).append(issue)


def _validate_formula_reference(
    path: Path,
    location: str,
    reference: str,
    telemetry_names: set[str],
    result: ValidationResult,
) -> None:
    field, _, _ = reference.partition(".")
    if field not in telemetry_names:
        result.issues.append(ValidationIssue(path, location, f"unknown formula reference '$.{reference}'"))


def _validate_replay_jsonl(path: Path, location: str, extra: dict[str, Any], result: ValidationResult) -> None:
    source = extra.get("path")
    field_name = extra.get("field")
    if not isinstance(source, str):
        result.issues.append(ValidationIssue(path, f"{location}.path", "replay_jsonl requires a path"))
        return
    if not isinstance(field_name, str):
        result.issues.append(ValidationIssue(path, f"{location}.field", "replay_jsonl requires a field"))
        return

    replay_path = Path(source)
    if not replay_path.is_file():
        result.issues.append(ValidationIssue(path, f"{location}.path", f"replay file '{replay_path}' does not exist"))
        return

    found = False
    try:
        with replay_path.open(encoding="utf-8") as handle:
            for line_number, line in enumerate(handle, start=1):
                if not line.strip():
                    continue
                try:
                    payload = json.loads(line)
                except json.JSONDecodeError as exc:
                    result.issues.append(
                        ValidationIssue(path, f"{location}.path", f"invalid JSONL at line {line_number}: {exc.msg}")
                    )
                    return
                if _extract_replay_field(payload, field_name) is not None:
                    found = True
                    break
    except OSError as exc:
        result.issues.append(ValidationIssue(path, f"{location}.path", str(exc)))
        return

    if not found:
        result.issues.append(
            ValidationIssue(path, f"{location}.field", f"field '{field_name}' was not found in replay file")
        )


def _validate_replay_csv(path: Path, location: str, extra: dict[str, Any], result: ValidationResult) -> None:
    source = extra.get("path")
    field_name = extra.get("field")
    if not isinstance(source, str):
        result.issues.append(ValidationIssue(path, f"{location}.path", "replay_csv requires a path"))
        return
    if not isinstance(field_name, str):
        result.issues.append(ValidationIssue(path, f"{location}.field", "replay_csv requires a field"))
        return

    replay_path = Path(source)
    if not replay_path.is_file():
        result.issues.append(ValidationIssue(path, f"{location}.path", f"replay file '{replay_path}' does not exist"))
        return

    try:
        with replay_path.open(newline="", encoding="utf-8") as handle:
            reader = csv.DictReader(handle)
            if reader.fieldnames is None or field_name not in reader.fieldnames:
                result.issues.append(
                    ValidationIssue(path, f"{location}.field", f"field '{field_name}' was not found in replay file")
                )
    except OSError as exc:
        result.issues.append(ValidationIssue(path, f"{location}.path", str(exc)))


def _extract_replay_field(payload: Any, field_name: str) -> Any:
    if not isinstance(payload, dict):
        return None
    if field_name in payload:
        return payload[field_name]
    telemetry = payload.get("telemetry")
    if isinstance(telemetry, dict) and field_name in telemetry:
        return telemetry[field_name]

    cursor: Any = payload
    for part in field_name.removeprefix("$.").split("."):
        if not isinstance(cursor, dict) or part not in cursor:
            return None
        cursor = cursor[part]
    return cursor


def _validate_control(
    path: Path,
    location: str,
    control: ControlConfig,
    device: DeviceConfig,
    result: ValidationResult,
) -> None:
    if control.min is not None and control.max is not None and control.min > control.max:
        result.issues.append(ValidationIssue(path, f"{location}.min", "minimum cannot be greater than maximum"))

    target_paths = []
    if control.targets:
        target_paths.append((f"{location}.target", control.targets))
    if control.effects:
        target_paths.extend((f"{location}.effects.{target}", target) for target in control.effects)
    if not target_paths:
        result.issues.append(ValidationIssue(path, location, "control must define a target or effects"))
        return

    for target_location, target in target_paths:
        _validate_target_path(path, target_location, target, device, result, write=True)


def _validate_target_path(
    path: Path,
    location: str,
    target: str,
    device: DeviceConfig,
    result: ValidationResult,
    *,
    write: bool,
) -> None:
    field, _, _ = target.partition(".")
    if field not in device.telemetry:
        result.issues.append(ValidationIssue(path, location, f"unknown telemetry target '{field}'"))
        return
    if write:
        message = unwritable_target_message(device, target)
        if message:
            result.warnings.append(ValidationIssue(path, location, message))


def control_write_warnings(device: DeviceConfig) -> list[str]:
    messages = []
    for name, control in device.controls.items():
        targets = ([control.targets] if control.targets else []) + list(control.effects or {})
        for target in targets:
            message = unwritable_target_message(device, target)
            if message:
                messages.append(f"{device.device}: control '{name}' targets {message}")
    return messages


def unwritable_target_message(device: DeviceConfig, target: str) -> str | None:
    field, _, attribute = target.partition(".")
    config = device.telemetry.get(field)
    if config is None:
        return f"unknown telemetry target '{field}'"
    generator_type = default_registry().generator_types.get(config.generator)
    writable = writable_attributes(generator_type)
    attribute = attribute or "current"
    if writable is None or attribute in writable:
        return None
    return (
        f"'{target}': {config.generator} has no writable attribute '{attribute}'; "
        f"writable attributes: {', '.join(sorted(writable))}"
    )
