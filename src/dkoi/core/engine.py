import copy
from collections import deque
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Optional, TypeAlias
import random
import yaml
from dkoi.core.bus import DeviceSample, Histogram, TickBus, TickEvent
from dkoi.core.compose import expand_scenario
from dkoi.core.clock import TickClock, seconds_to_ticks
from dkoi.core.profiles import apply_profile_defaults
from dkoi.core.expect import failure, is_operator_map, show
from dkoi.core.observe import Observations, describe, matches
from dkoi.core.schema import (
    DeviceConfig,
    ModbusTransportConfig,
    ProjectConfig,
    ScenarioAssertionConfig,
    ScenarioConfig,
    ScenarioFaultConfig,
)
from dkoi.core.generators import signal_seed
from dkoi.core.device import Device
from dkoi.core.transport_capabilities import default_transport_capabilities, project_transport_capabilities

PROJECT_FILENAMES = ("dkoi.yaml", "dkoi.yml", "project.yaml", "project.yml")
# tick 0 of a run whose timestamps must repeat: the manual clock, and dkoi step
FIXED_EPOCH = 1767225600.0
RandomState: TypeAlias = tuple[Any, ...]
TRACE_TICKS = 50


@dataclass(frozen=True)
class ScenarioAssertionResult:
    scenario: str
    index: int
    at: float
    passed: bool
    failures: list[str]
    tick: int = 0


@dataclass
class ScenarioRampEffect:
    target: str
    start_tick: int
    end_tick: int
    start_value: float
    end_value: float


@dataclass
class ScenarioSpikeEffect:
    target: str
    end_tick: int
    value: Any
    restore_value: Any


@dataclass
class ActiveFault:
    """A fault of the timeline, active for the ticks after start up to end."""

    config: "ScenarioFaultConfig"
    start: int
    end: int
    held: Any = None
    rng: random.Random | None = None


@dataclass
class _DeviceSnapshot:
    generators: dict[str, Any]
    state: dict[str, Any]
    alarm_state: dict[str, dict[str, Any]]
    control_values: dict[str, Any]
    alarm_timers: dict[str, Any]


@dataclass
class _EngineSnapshot:
    devices: dict[str, _DeviceSnapshot]
    random_state: "RandomState | None"


def schema_files(folder: Path, schema: str) -> list[Path]:
    """The *.yaml files of a folder, and each *.yml file that declares the schema, so a stray
    .yml file is not read. Two files with the same name and different extensions are an error."""
    files = sorted(folder.glob("*.yaml"))
    for path in sorted(folder.glob("*.yml")):
        try:
            declared = read_yaml_mapping(path).get("schema")
        except (OSError, ValueError):
            continue
        if declared == schema:
            files.append(path)
    stems: dict[str, Path] = {}
    for path in files:
        if path.stem in stems:
            raise ValueError(f"{stems[path.stem].name} and {path.name} share a name; rename one")
        stems[path.stem] = path
    return sorted(files)


def read_yaml_mapping(path: Path) -> dict[str, Any]:
    with path.open() as f:
        raw = yaml.safe_load(f) or {}
    if not isinstance(raw, dict):
        raise ValueError(f"'{path}' must contain a YAML mapping")
    return raw


def find_project_file(project_dir: Path) -> Path | None:
    for name in PROJECT_FILENAMES:
        candidate = project_dir / name
        if candidate.is_file():
            return candidate
    return None


def resolve_device_resource_paths(raw: dict[str, Any], base_dir: Path) -> dict[str, Any]:
    telemetry = raw.get("telemetry")
    if not isinstance(telemetry, dict):
        return raw

    replay_generators = {"replay_csv", "replay_jsonl"}
    for config in telemetry.values():
        if not isinstance(config, dict) or config.get("generator") not in replay_generators or "path" not in config:
            continue
        replay_path = Path(str(config["path"]))
        if not replay_path.is_absolute():
            replay_path = (base_dir / replay_path).resolve()
        config["path"] = str(replay_path)
    return raw


class Engine:
    def __init__(self) -> None:
        self.devices: dict[str, Device] = {}
        self.tick_interval: float | None = None
        self.tick_count: int = 0
        self._clock = TickClock()
        self.seed: int | None = None
        self.rng_mode = "streams"
        self.bus = TickBus()
        self.epoch: float | None = None
        self.publish_mode = "interval"
        self.clock_mode = "realtime"
        self.speed = 1.0
        self.paused = False
        self.last_tick_lag = 0.0
        self.tick_error: str | None = None
        self.tick_duration = Histogram()
        self.device_value_metrics = True
        self._start_wall = time.time()
        self._dropout_modbus: dict[str, str] = {}
        self._last_published: dict[str, dict[str, Any]] = {}
        self._random_state: RandomState | None = None
        self.scenarios: dict[str, ScenarioConfig] = {}
        self.active_scenario: ScenarioConfig | None = None
        self._applied_scenario_steps: set[int] = set()
        self._evaluated_scenario_assertions: set[int] = set()
        self.scenario_assertion_results: list[ScenarioAssertionResult] = []
        self.observations = Observations()
        self._alarm_fired: dict[str, float] = {}
        self.faults: list[ActiveFault] = []
        self.scenario_traces: dict[int, list[dict[str, Any]]] = {}
        self._trace_history: deque[dict[str, Any]] = deque(maxlen=TRACE_TICKS + 1)
        self._trace_open: dict[int, int] = {}
        self._active_ramps: list[ScenarioRampEffect] = []
        self._active_spikes: list[ScenarioSpikeEffect] = []
        self._dropout_until: dict[str, int] = {}
        self._scenario_start_tick: int = 0
        self._scenario_snapshot: _EngineSnapshot | None = None
        self.metrics_enabled = False
        self.project_file: Path | None = None
        self.kafka_topic_strategy = "per_device"
        self.modbus_settings = ModbusTransportConfig()
        self.mqtt_topic_prefix = "dkoi"
        self.mqtt_telemetry_topic_template = "{prefix}/{device}/telemetry"
        self.runtime_capabilities: dict[str, Any] = {
            "clock": "realtime",
            "tick": None,
            "scale": 1,
            "seed": None,
            "speed": 1.0,
        }
        self.docs_capabilities: dict[str, Any] = {"openapi": True, "asyncapi": False}
        self.observability_capabilities: dict[str, Any] = {"metrics": False, "logs": "text"}
        self.transport_capabilities: dict[str, dict[str, Any]] = default_transport_capabilities(self.mqtt_topic_prefix)

    def load_path(self, path: Path, scale: int | None = None) -> ProjectConfig | None:
        self.tick_error = None
        if path.is_file():
            return self.load_project(path, scale)
        if not path.is_dir():
            raise NotADirectoryError(f"'{path}' is not a directory")

        project_file = find_project_file(path)
        if project_file:
            return self.load_project(project_file, scale)

        self.load_schemas(path, scale or 1)
        return None

    def load_project(self, project_file: Path, scale: int | None = None) -> ProjectConfig:
        raw = read_yaml_mapping(project_file)
        raw = apply_profile_defaults(raw)
        project = ProjectConfig(**raw)
        self.project_file = project_file
        self.modbus_settings = project.transports.modbus
        self.kafka_topic_strategy = project.transports.kafka.topic_strategy
        self.rng_mode = project.runtime.rng
        self.publish_mode = project.runtime.publish
        self.clock_mode = project.runtime.clock
        self.speed = project.runtime.speed
        self.epoch = project.runtime.epoch
        self.configure_runtime(tick_interval=project.runtime.tick, seed=project.runtime.seed)
        self.metrics_enabled = project.observability.metrics
        self.device_value_metrics = project.observability.device_values
        self.runtime_capabilities = {
            "clock": project.runtime.clock,
            "tick": project.runtime.tick,
            "scale": scale if scale is not None else project.runtime.scale,
            "seed": project.runtime.seed,
            "speed": project.runtime.speed,
        }
        self.docs_capabilities = {
            "openapi": project.docs.openapi,
            "asyncapi": project.docs.asyncapi,
        }
        self.observability_capabilities = {
            "metrics": project.observability.metrics,
            "logs": project.observability.logs,
        }
        self.mqtt_topic_prefix = project.transports.mqtt.topic_prefix.strip("/") or "dkoi"
        self.mqtt_telemetry_topic_template = project.transports.mqtt.telemetry_topic
        self.transport_capabilities = project_transport_capabilities(project.transports, self.mqtt_topic_prefix)
        device_dir = (project_file.parent / project.devices.path).resolve()
        self.load_schemas(device_dir, scale if scale is not None else project.runtime.scale)
        scenario_dir = (project_file.parent / project.scenarios.path).resolve()
        if scenario_dir.is_dir():
            self.load_scenarios(scenario_dir)
            if project.scenarios.default:
                self.activate_scenario(project.scenarios.default)
        elif project.scenarios.default:
            raise NotADirectoryError(f"'{scenario_dir}' is not a directory")
        return project

    def load_schemas(self, schema_dir: Path, scale: int = 1) -> None:
        if not schema_dir.is_dir():
            raise NotADirectoryError(f"'{schema_dir}' is not a directory")

        for path in schema_files(schema_dir, "dkoi.device/v1"):
            raw = read_yaml_mapping(path)
            if raw.get("schema") == "dkoi.project/v1":
                continue
            raw = resolve_device_resource_paths(raw, path.parent)

            base_cfg = DeviceConfig(**raw)

            for i in range(1, scale + 1):
                cfg = base_cfg.model_copy(deep=True)
                if scale > 1:
                    cfg.device = f"{base_cfg.device}_{i:04d}"
                    cfg.id = cfg.device
                    self._vary(cfg)
                self.devices[cfg.device] = Device(cfg, seed=self.seed, rng=self.rng_mode)
                self.devices[cfg.device].last_tick_time = self.ts

    def _vary(self, cfg: DeviceConfig) -> None:
        for name, field in cfg.telemetry.items():
            for parameter, percent in (field.vary or {}).items():
                value = field.initial if parameter == "initial" else (field.model_extra or {}).get(parameter)
                if isinstance(value, bool) or not isinstance(value, int | float):
                    raise ValueError(f"{cfg.device}: vary.{parameter} of '{name}' needs a number to vary")
                stream = (
                    random.Random(signal_seed(self.seed, cfg.device, f"vary:{name}:{parameter}"))
                    if self.seed is not None
                    else random.Random()
                )
                varied = value * (1 + stream.uniform(-percent, percent) / 100)
                setattr(field, parameter, varied)

    def load_scenarios(self, scenario_dir: Path) -> None:
        if not scenario_dir.is_dir():
            raise NotADirectoryError(f"'{scenario_dir}' is not a directory")

        raws = [read_yaml_mapping(path) for path in schema_files(scenario_dir, "dkoi.scenario/v1")]
        raws = [raw for raw in raws if raw.get("schema") == "dkoi.scenario/v1"]
        library = {str(raw.get("name")): raw for raw in raws}
        for raw in raws:
            scenario = ScenarioConfig(**expand_scenario(raw, library))
            self.scenarios[scenario.name] = scenario

    @property
    def elapsed(self) -> float:
        return self._clock.elapsed

    @property
    def epoch_seconds(self) -> float:
        """Unix time of tick 0: the explicit epoch, the fixed epoch under the manual clock, else the start time."""
        if self.epoch is not None:
            return self.epoch
        if self.clock_mode == "manual":
            return FIXED_EPOCH
        return self._start_wall

    @property
    def ts(self) -> float:
        return self.epoch_seconds + self.elapsed

    def use_fixed_epoch(self) -> None:
        """Make timestamps repeat between runs, unless the project sets its own epoch."""
        if self.epoch is None:
            self.epoch = FIXED_EPOCH
        for device in self.devices.values():
            device.last_tick_time = self.ts

    def is_offline(self, device_id: str) -> bool:
        until = self._dropout_until.get(device_id)
        return until is not None and until > self.tick_count

    def dropout_modbus(self, device_id: str) -> str:
        return self._dropout_modbus.get(device_id, "silent")

    def publish_period(self, device: Device) -> int:
        """Ticks between two publications of the device: its interval in ticks, at least 1."""
        if self.publish_mode == "every_tick":
            return 1
        return max(1, seconds_to_ticks(device.interval, self.step_interval()))

    @property
    def scenario_tick(self) -> int:
        return self.tick_count - self._scenario_start_tick

    @property
    def applied_scenario_steps(self) -> int:
        return len(self._applied_scenario_steps)

    def scenario_ticks(self, seconds: float) -> int:
        return seconds_to_ticks(seconds, self.step_interval())

    def get_device(self, device_id: str) -> Optional[Device]:
        return self.devices.get(device_id)

    def step_interval(self) -> float:
        if self.tick_interval is not None:
            return self.tick_interval
        if not self.devices:
            return 0.5
        return min(device.interval for device in self.devices.values())

    def tick(self, time_step: float | None = None) -> dict[str, dict[str, Any]]:
        step = time_step if time_step is not None else self.step_interval()
        previous_random_state = random.getstate()
        if self._random_state is not None:
            random.setstate(self._random_state)

        started = time.perf_counter()
        try:
            for device in self.devices.values():
                if self._is_device_dropped(device.id):
                    continue
                device.tick(step, self._clock.elapsed + step)
            self.tick_count += 1
            self._clock.advance(step)
            self._apply_due_scenario_steps()
            self._apply_active_scenario_effects()
            self._apply_signal_faults()
            self._evaluate_due_scenario_assertions()
            snapshot = {device.id: device.published_state() for device in self.devices.values()}
            if self.active_scenario is not None:
                self._trace_tick(snapshot)
            self.tick_duration.observe(time.perf_counter() - started)
            # Lost as REST and Modbus see it after this tick's steps, not before them.
            lost = {device_id for device_id in self.devices if self.is_offline(device_id)}
            self._publish_tick(snapshot, lost)
            if self._random_state is not None:
                self._random_state = random.getstate()
            return snapshot
        finally:
            if self._random_state is not None:
                random.setstate(previous_random_state)

    def _publish_tick(self, snapshot: dict[str, dict[str, Any]], offline: set[str]) -> None:
        ts = self.ts
        samples = {}
        for device in self.devices.values():
            device.last_tick_time = ts
            if device.id in offline or self.tick_count % self.publish_period(device):
                continue
            values = snapshot[device.id]
            previous = self._last_published.get(device.id, {})
            changed = frozenset(name for name, value in values.items() if previous.get(name, object()) != value)
            self._last_published[device.id] = values
            samples[device.id] = DeviceSample(device.id, values, dict(device.alarm_state), changed)
        events = tuple(
            event | {"ts": ts, "seq": self.tick_count}
            for device in self.devices.values()
            for event in device.pop_alarm_events()
        )
        faults: dict[str, tuple[str, ...]] = {}
        for fault in self.faults:
            if fault.start < self.tick_count <= fault.end:
                faults[fault.config.device] = (*faults.get(fault.config.device, ()), fault.config.kind)
        skews = {
            device_id: sum(config.skew for config in self.active_faults(device_id, "timestamp_skew"))
            for device_id in faults
            if "timestamp_skew" in faults[device_id]
        }
        dropped = {device_id for device_id, kinds in faults.items() if "mqtt_disconnect" in kinds}
        self.bus.publish(
            TickEvent(
                self.tick_count,
                ts,
                self.elapsed,
                samples,
                frozenset(offline),
                events,
                faults,
                skews,
                frozenset(dropped),
            )
        )

    def ack_alarm(self, device_id: str, name: str) -> dict[str, Any]:
        """Acknowledge an alarm; the acked event goes out with the next tick."""
        device = self.devices[device_id]
        return device.ack_alarm(name)

    def advance(self, ticks: int) -> dict[str, Any]:
        """Run ticks now, as the manual clock does on request, and return the state and the new assertion results."""
        first_result = len(self.scenario_assertion_results)
        snapshot: dict[str, dict[str, Any]] = {}
        for _ in range(ticks):
            snapshot = self.tick()
        return {
            "telemetry": snapshot,
            "assertions": self.scenario_assertion_results[first_result:],
        }

    def clock_status(self) -> dict[str, Any]:
        return {
            "mode": self.clock_mode,
            "tick": self.tick_count,
            "tickInterval": self.step_interval(),
            "elapsed": self.elapsed,
            "ts": self.ts,
            "speed": self.speed,
            "paused": self.paused,
        }

    def seed_random(self, seed: int | None) -> None:
        self.seed = seed
        self._random_state = random.Random(seed).getstate() if seed is not None else None
        for device in self.devices.values():
            device.seed_metadata(seed)
            device.seed_streams(seed, self.rng_mode)

    def configure_runtime(self, *, tick_interval: float | None = None, seed: int | None = None) -> None:
        if tick_interval is not None:
            self.tick_interval = tick_interval
            self.runtime_capabilities["tick"] = tick_interval
        if seed is not None:
            self.seed_random(seed)
            self.runtime_capabilities["seed"] = seed

    def activate_scenario(self, name: str) -> None:
        scenario = self.scenarios.get(name)
        if scenario is None:
            raise ValueError(f"Unknown scenario '{name}'")
        if self._scenario_snapshot is None:
            self._scenario_snapshot = self._take_snapshot()
        self._clear_scenario_progress()
        self.active_scenario = scenario
        self._scenario_start_tick = self.tick_count
        if scenario.seed is not None:
            self.seed_random(scenario.seed)
        self._apply_due_scenario_steps()
        self._apply_active_scenario_effects()
        self._evaluate_due_scenario_assertions()
        # A check at 0 s can fail before any tick. Give it its trace now, not one tick later.
        self._trace_tick({device.id: device.published_state() for device in self.devices.values()})

    def reset_scenario(self, *, restore_devices: bool = True) -> None:
        """Stop the active scenario.

        With restore_devices, every device returns to the state it had when the
        first scenario since the last reset started, including the random stream.
        """
        self.active_scenario = None
        self._clear_scenario_progress()
        if restore_devices and self._scenario_snapshot is not None:
            self._restore_snapshot(self._scenario_snapshot)
        self._scenario_snapshot = None

    def _clear_scenario_progress(self) -> None:
        self._applied_scenario_steps = set()
        self._evaluated_scenario_assertions = set()
        self.scenario_assertion_results = []
        self.scenario_traces = {}
        self._trace_history.clear()
        self._trace_open = {}
        self.observations.clear()
        self._alarm_fired = {}
        self.faults = []
        self._active_ramps = []
        self._active_spikes = []
        self._dropout_until = {}

    def _take_snapshot(self) -> _EngineSnapshot:
        return _EngineSnapshot(
            devices={
                device_id: _DeviceSnapshot(
                    generators=copy.deepcopy(device.telemetry_generators),
                    state=copy.deepcopy(device.state),
                    alarm_state=copy.deepcopy(device.alarm_state),
                    control_values=copy.deepcopy(device.control_values),
                    alarm_timers=copy.deepcopy(device._alarm_timers),
                )
                for device_id, device in self.devices.items()
            },
            random_state=self._random_state,
        )

    def _restore_snapshot(self, snapshot: _EngineSnapshot) -> None:
        for device_id, saved in snapshot.devices.items():
            device = self.devices.get(device_id)
            if device is None:
                continue
            device.telemetry_generators = copy.deepcopy(saved.generators)
            device.state = copy.deepcopy(saved.state)
            device.alarm_state = copy.deepcopy(saved.alarm_state)
            device.control_values = copy.deepcopy(saved.control_values)
            device._alarm_timers = copy.deepcopy(saved.alarm_timers)
        self._random_state = snapshot.random_state

    def scenario_assertions_passed(self) -> bool:
        return all(result.passed for result in self.scenario_assertion_results)

    def scenario_assertions_complete(self) -> bool:
        return self.active_scenario is None or len(self.scenario_assertion_results) == len(
            self.active_scenario.assertions
        )

    def _apply_due_scenario_steps(self) -> None:
        if self.active_scenario is None:
            return

        for index, step in enumerate(self.active_scenario.timeline):
            if index in self._applied_scenario_steps or self.scenario_ticks(step.at) > self.scenario_tick:
                continue
            for target, value in step.set_values.items():
                self._apply_scenario_set(target, value)
            if step.ramp is not None:
                self._start_scenario_ramp(step.ramp.target_values(), self.scenario_ticks(step.ramp.over))
            for target, spike in step.spike.items():
                self._start_scenario_spike(target, spike.value, self.scenario_ticks(spike.duration))
            if step.dropout is not None:
                self._dropout_modbus[step.dropout.device] = step.dropout.modbus
                self._dropout_until[step.dropout.device] = max(
                    self._dropout_until.get(step.dropout.device, self.tick_count),
                    self.tick_count + self.scenario_ticks(step.dropout.duration),
                )
            if step.action is not None:
                self._run_scenario_action(step.action)
            if step.fault is not None:
                self._start_fault(step.fault)
            self._applied_scenario_steps.add(index)

    def _trace_tick(self, snapshot: dict[str, dict[str, Any]]) -> None:
        line = {"tick": self.scenario_tick, "seq": self.tick_count, "ts": self.ts, "devices": snapshot}
        self._trace_history.append(line)
        for index, remaining in list(self._trace_open.items()):
            self.scenario_traces[index].append(line)
            if remaining <= 1:
                del self._trace_open[index]
            else:
                self._trace_open[index] = remaining - 1
        for result in self.scenario_assertion_results:
            if not result.passed and result.index not in self.scenario_traces:
                self.scenario_traces[result.index] = list(self._trace_history)
                self._trace_open[result.index] = TRACE_TICKS

    def start_fault(self, config: ScenarioFaultConfig) -> None:
        """Start a fault now, as a timeline step does (for POST /faults)."""
        self._start_fault(config)

    def _start_fault(self, config: ScenarioFaultConfig) -> None:
        device = self.devices.get(config.device)
        if device is None:
            raise ValueError(f"Unknown scenario device '{config.device}'")
        held = device.state.get(config.field) if config.field else None
        stream = random.Random(
            signal_seed(self.seed, config.device, f"fault:{config.kind}:{config.field}")
            if self.seed is not None
            else None
        )
        self.faults.append(
            ActiveFault(config, self.tick_count, self.tick_count + self.scenario_ticks(config.duration), held, stream)
        )

    def active_faults(self, device_id: str, kind: str | None = None) -> list[ScenarioFaultConfig]:
        return [
            fault.config
            for fault in self.faults
            if fault.config.device == device_id
            and fault.start < self.tick_count <= fault.end
            and (kind is None or fault.config.kind == kind)
        ]

    def fault_roll(self, device_id: str, kind: str, seq: int | None = None) -> bool:
        """True when a fault of this kind applies to the message of tick seq (the current tick by default):
        a draw from the fault's seeded stream."""
        tick = self.tick_count if seq is None else seq
        for fault in self.faults:
            config = fault.config
            if config.device == device_id and config.kind == kind and fault.start < tick <= fault.end:
                return config.probability >= 1 or (fault.rng is not None and fault.rng.random() < config.probability)
        return False

    def _apply_signal_faults(self) -> None:
        dt = self.step_interval()
        for fault in self.faults:
            config = fault.config
            if not fault.start < self.tick_count <= fault.end or config.field is None:
                continue
            device = self.devices.get(config.device)
            if device is None:
                continue
            if self.is_offline(device.id):
                continue
            if config.kind == "stuck":
                device.state[config.field] = fault.held
                device.evaluate_alarms()
                continue
            value = device.state.get(config.field)
            if not isinstance(value, int | float):
                continue
            if config.kind == "drift":
                device.state[config.field] = value + config.rate * (self.tick_count - fault.start) * dt
            elif config.kind == "noise_burst" and fault.rng is not None:
                if config.probability >= 1 or fault.rng.random() < config.probability:
                    device.state[config.field] = value + fault.rng.gauss(0.0, config.sigma)
            elif config.kind == "quantize":
                device.state[config.field] = round(value / config.step) * config.step
            device.evaluate_alarms()

    def _run_scenario_action(self, action: dict[str, Any]) -> None:
        """Call a scenario action plugin with the engine and the step's options."""
        from dkoi.core.plugins import default_registry

        name = action["name"]
        target = default_registry()._catalog["scenario_action"].get(name)
        if target is None:
            raise ValueError(f"no scenario action plugin is named '{name}'")
        options = {key: value for key, value in action.items() if key != "name"}
        run: Any = getattr(target, "apply", target)
        run(self, **options)

    def _apply_scenario_set(self, target: str, value: Any) -> None:
        self._set_scenario_target(target, value)

    def _start_scenario_ramp(self, targets: dict[str, Any], duration_ticks: int) -> None:
        for target, value in targets.items():
            start_value = self._get_scenario_target(target)
            try:
                numeric_start = float(start_value)
                numeric_end = float(value)
            except (TypeError, ValueError) as exc:
                raise ValueError(f"Scenario ramp target '{target}' requires numeric values") from exc
            self._active_ramps.append(
                ScenarioRampEffect(
                    target=target,
                    start_tick=self.tick_count,
                    end_tick=self.tick_count + duration_ticks,
                    start_value=numeric_start,
                    end_value=numeric_end,
                )
            )

    def _start_scenario_spike(self, target: str, value: Any, duration_ticks: int) -> None:
        self._active_spikes.append(
            ScenarioSpikeEffect(
                target=target,
                end_tick=self.tick_count + duration_ticks,
                value=value,
                restore_value=next(
                    (spike.restore_value for spike in self._active_spikes if spike.target == target),
                    self._get_scenario_target(target),
                ),
            )
        )
        self._set_scenario_target(target, value)

    def _apply_active_scenario_effects(self) -> None:
        active_ramps = []
        for ramp in self._active_ramps:
            if self.tick_count >= ramp.end_tick:
                self._set_scenario_target(ramp.target, ramp.end_value)
                continue
            progress = (self.tick_count - ramp.start_tick) / (ramp.end_tick - ramp.start_tick)
            value = ramp.start_value + (ramp.end_value - ramp.start_value) * max(0.0, min(1.0, progress))
            self._set_scenario_target(ramp.target, value)
            active_ramps.append(ramp)
        self._active_ramps = active_ramps

        active_spikes = [spike for spike in self._active_spikes if self.tick_count < spike.end_tick]
        still_spiked = {spike.target for spike in active_spikes}
        for spike in self._active_spikes:
            if self.tick_count >= spike.end_tick and spike.target not in still_spiked:
                self._set_scenario_target(spike.target, spike.restore_value)
        for spike in active_spikes:
            self._set_scenario_target(spike.target, spike.value)
        self._active_spikes = active_spikes

    def _is_device_dropped(self, device_id: str) -> bool:
        until = self._dropout_until.get(device_id)
        if until is None:
            return False
        if until <= self.tick_count:
            del self._dropout_until[device_id]
            return False
        return True

    def _set_scenario_target(self, target: str, value: Any) -> None:
        device, device_target = self._resolve_scenario_device_target(target)
        device.apply_target(device_target, value)

    def _get_scenario_target(self, target: str) -> Any:
        device, device_target = self._resolve_scenario_device_target(target)
        field, _, attr = device_target.partition(".")
        if field == "alarms" and field not in device.state:
            name, _, key = attr.partition(".")
            if name not in device.alarm_state:
                raise ValueError(f"Unknown scenario alarm '{target}'")
            return device.alarm_state[name].get(key or "active")
        if field not in device.state:
            raise ValueError(f"Unknown scenario telemetry field '{field}'")
        if not attr or attr == "current":
            return device.state[field]
        generator: Any = device.telemetry_generators[field]
        if not hasattr(generator, attr):
            raise ValueError(f"Unknown scenario telemetry attribute '{target}'")
        return getattr(generator, attr)

    def _resolve_scenario_device_target(self, target: str) -> tuple[Device, str]:
        device_id, separator, device_target = target.partition(".")
        if not separator:
            raise ValueError(f"Scenario target '{target}' must include a device id and telemetry field")
        device = self.get_device(device_id)
        if device is None:
            raise ValueError(f"Unknown scenario device '{device_id}'")
        return device, device_target

    def scenario_seconds(self) -> float:
        return self.scenario_tick * self.step_interval()

    def record_message(self, channel: str, payload: Any, topic: str | None = None) -> bool:
        """Record a message from the system under test on an mqtt or http observe channel; False when the
        active scenario has no such channel."""
        if self.active_scenario is None or channel not in self.active_scenario.observe:
            return False
        self.observations.record(channel, self.scenario_seconds(), payload, topic)
        return True

    def record_write(self, source: str, device: str, write: dict[str, Any]) -> None:
        if self.active_scenario is None:
            return
        for name, channel in self.active_scenario.observe.items():
            config = getattr(channel, source, None)
            if config is not None and config.get("device", device) == device:
                self.observations.record(name, self.scenario_seconds(), {"device": device, **write})

    def _track_alarm_activations(self) -> None:
        now = self.scenario_seconds()
        for device in self.devices.values():
            for name, state in device.alarm_state.items():
                if state.get("active"):
                    self._alarm_fired.setdefault(f"{device.id}.{name}", now)

    def _assertion_window(self, assertion: ScenarioAssertionConfig) -> tuple[float, float] | None:
        alarm = assertion.anchor_alarm
        if alarm is None:
            return assertion.window
        fired = self._alarm_fired.get(alarm)
        if fired is None or assertion.within is None:
            return None
        return fired, fired + assertion.within

    def _evaluate_due_scenario_assertions(self) -> None:
        """Decide each assertion whose window has started: at checks its one tick, during fails at the first
        tick that does not hold and passes at its end, and within passes at the first tick that holds."""
        if self.active_scenario is None:
            return
        self._track_alarm_activations()
        tick = self.scenario_tick
        for index, assertion in enumerate(self.active_scenario.assertions):
            if index in self._evaluated_scenario_assertions:
                continue
            window = self._assertion_window(assertion)
            if window is None:
                continue
            start, end = (self.scenario_ticks(seconds) for seconds in window)
            if tick < start or (assertion.at is not None and tick < end):
                continue
            if assertion.message is not None or assertion.write is not None:
                self._evaluate_observed(index, assertion, window, tick >= end)
                continue
            failures = self._assertion_failures(assertion.expect, tick, plain=assertion.at is not None)
            if assertion.within is not None:
                if failures and tick < end:
                    continue
                if failures:
                    span = f"between {window[0]:g}s and {window[1]:g}s"
                    failures = [f"never held {span}; last {failure}" for failure in failures]
            elif assertion.during is not None and not failures and tick < end:
                continue
            self._record_assertion(index, window[0] if assertion.during else window[1], failures, tick)

    def _evaluate_observed(
        self, index: int, assertion: ScenarioAssertionConfig, window: tuple[float, float], ended: bool
    ) -> None:
        channel = assertion.message or assertion.write or ""
        kind = "message" if assertion.message is not None else "write"
        seen = self.observations.between(channel, *window)
        hits = [item for item in seen if self._observed_matches(assertion, item.payload)]
        wanted = describe(assertion.match) if assertion.message is not None else self._describe_write(assertion)
        if assertion.within is not None:
            span = f"within {assertion.within:g}s after {assertion.after}"
        else:
            span = f"between {window[0]:g}s and {window[1]:g}s"
        tick = self.scenario_tick
        if assertion.never:
            if hits:
                failure = (
                    f"a {kind} on {channel} matching {wanted} arrived at {hits[0].t:g}s, {span}, where none should"
                )
                self._record_assertion(index, window[0], [failure], tick)
            elif ended:
                self._record_assertion(index, window[1], [], tick)
            return
        if len(hits) >= assertion.count:
            self._record_assertion(index, hits[assertion.count - 1].t, [], tick)
        elif ended:
            found = "no" if not hits else f"only {len(hits)} of {assertion.count}"
            plural = "s" if assertion.count > 1 else ""
            failure = f"{found} {kind}{plural} on {channel} matching {wanted} {span} ({len(seen)} {kind}s observed)"
            self._record_assertion(index, window[1], [failure], tick)

    @staticmethod
    def _observed_matches(assertion: ScenarioAssertionConfig, payload: Any) -> bool:
        if assertion.message is not None:
            return matches(payload, assertion.match)
        if assertion.node is not None:
            if payload.get("node") != assertion.node:
                return False
        elif assertion.register_ is not None:
            table = "coil" if assertion.register_.table == "coil" else "holding_register"
            if (payload.get("table"), payload.get("register")) != (table, assertion.register_.address):
                return False
        return assertion.value is None or failure(assertion.value, payload.get("value")) is None

    @staticmethod
    def _describe_write(assertion: ScenarioAssertionConfig) -> str:
        if assertion.node is not None:
            where = f"node {assertion.node}"
        else:
            assert assertion.register_ is not None
            where = f"{assertion.register_.table} {assertion.register_.address}"
        return where if assertion.value is None else f"{where} with value {assertion.value!r}"

    def _assertion_failures(self, expect: dict[str, Any], tick: int, *, plain: bool) -> list[str]:
        failures = []
        for target, expected in expect.items():
            actual = self._read_scenario_target(target)
            reason = failure(expected, actual)
            if reason is None:
                continue
            if plain and not is_operator_map(expected):
                failures.append(f"{target}: {reason}")
            else:
                failures.append(f"{target}={show(actual)} at tick {tick} {reason}")
        return failures

    def _record_assertion(self, index: int, at: float, failures: list[str], tick: int) -> None:
        assert self.active_scenario is not None
        self.scenario_assertion_results.append(
            ScenarioAssertionResult(
                scenario=self.active_scenario.name,
                index=index,
                at=at,
                passed=not failures,
                failures=failures,
                tick=tick,
            )
        )
        self._evaluated_scenario_assertions.add(index)

    def _read_scenario_target(self, target: str) -> Any:
        return self._get_scenario_target(target)
