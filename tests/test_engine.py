import pytest
from pathlib import Path
from dkoi.core.engine import Engine


def test_load_schemas_populates_devices(tmp_path: Path) -> None:
    schema = tmp_path / "device.yaml"
    schema.write_text(
        """
id: pump_01
interval: 1.0
telemetry:
  temp:
    type: float
    generator: constant
    value: 25.0
controls: {}
metadata: {}
"""
    )
    engine = Engine()
    engine.load_schemas(tmp_path)
    assert "pump_01" in engine.devices


def test_load_schemas_with_scale(tmp_path: Path) -> None:
    schema = tmp_path / "device.yaml"
    schema.write_text(
        """
id: sensor
interval: 0.5
telemetry:
  temp:
    type: float
    generator: constant
    value: 10.0
controls: {}
metadata: {}
"""
    )
    engine = Engine()
    engine.load_schemas(tmp_path, scale=3)
    assert len(engine.devices) == 3
    assert "sensor_0001" in engine.devices
    assert "sensor_0003" in engine.devices


def test_load_schemas_accepts_device_v1_id_and_duration(tmp_path: Path) -> None:
    schema = tmp_path / "pump.yaml"
    schema.write_text(
        """
schema: dkoi.device/v1
id: pump_01
kind: pump
site: plant_a
line: water_loop
interval: 1s
tags: [pump, water]
telemetry:
  pressure:
    type: float
    unit: bar
    generator: target_walk
    min: 0.0
    max: 10.0
    speed: 0.2
    initial: 4.5
controls:
  set_pressure:
    type: float
    target: pressure.target
    min: 0
    max: 10
alarms:
  high_pressure:
    condition: pressure > 9
    severity: warning
metadata: {}
"""
    )
    engine = Engine()
    engine.load_schemas(tmp_path)

    dev = engine.devices["pump_01"]
    assert dev.interval == 1.0
    assert dev.controls["set_pressure"].targets == "pressure.target"


def test_load_project_uses_device_path_and_runtime_scale(tmp_path: Path) -> None:
    devices = tmp_path / "devices"
    devices.mkdir()
    (devices / "sensor.yaml").write_text(
        """
schema: dkoi.device/v1
id: sensor
interval: 1s
telemetry:
  temp:
    type: float
    generator: constant
    value: 10.0
"""
    )
    project = tmp_path / "dkoi.yaml"
    project.write_text(
        """
schema: dkoi.project/v1
name: test-project
runtime:
  scale: 2
devices:
  path: ./devices
"""
    )

    engine = Engine()
    loaded = engine.load_path(tmp_path)

    assert loaded is not None
    assert loaded.name == "test-project"
    assert set(engine.devices) == {"sensor_0001", "sensor_0002"}


def test_load_project_applies_metrics_flag(tmp_path: Path) -> None:
    devices = tmp_path / "devices"
    devices.mkdir()
    (devices / "sensor.yaml").write_text(
        """
schema: dkoi.device/v1
id: sensor
interval: 1s
telemetry:
  temp:
    type: float
    generator: constant
    value: 10.0
"""
    )
    (tmp_path / "dkoi.yaml").write_text(
        """
schema: dkoi.project/v1
name: metrics-project
devices:
  path: ./devices
observability:
  metrics: true
"""
    )

    engine = Engine()
    engine.load_path(tmp_path)

    assert engine.metrics_enabled is True


def test_project_runtime_tick_controls_engine_step(tmp_path: Path) -> None:
    devices = tmp_path / "devices"
    devices.mkdir()
    (devices / "sensor.yaml").write_text(
        """
schema: dkoi.device/v1
id: sensor
interval: 10s
telemetry:
  temp:
    type: float
    generator: constant
    value: 10.0
"""
    )
    (tmp_path / "dkoi.yaml").write_text(
        """
schema: dkoi.project/v1
name: tick-project
runtime:
  tick: 250ms
devices:
  path: ./devices
"""
    )

    engine = Engine()
    engine.load_path(tmp_path)
    engine.tick()

    assert engine.step_interval() == 0.25
    assert engine.elapsed == 0.25


def test_project_runtime_seed_makes_ticks_repeatable(tmp_path: Path) -> None:
    devices = tmp_path / "devices"
    devices.mkdir()
    (devices / "sensor.yaml").write_text(
        """
schema: dkoi.device/v1
id: sensor
interval: 1s
telemetry:
  temp:
    type: float
    generator: random_walk
    min: 0.0
    max: 100.0
    step: 1.0
    initial: 50.0
"""
    )
    (tmp_path / "dkoi.yaml").write_text(
        """
schema: dkoi.project/v1
name: seeded-project
runtime:
  seed: 42
  tick: 1s
devices:
  path: ./devices
"""
    )

    first = Engine()
    second = Engine()
    first.load_path(tmp_path)
    second.load_path(tmp_path)

    assert first.tick() == second.tick()
    assert first.tick() == second.tick()


def test_replay_jsonl_generator_resolves_relative_to_schema_file(tmp_path: Path) -> None:
    devices = tmp_path / "devices"
    recordings = tmp_path / "recordings"
    devices.mkdir()
    recordings.mkdir()
    (recordings / "sensor.jsonl").write_text(
        """
{"device":"sensor","telemetry":{"temp":10.0}}
{"device":"sensor","telemetry":{"temp":11.5}}
""".strip()
        + "\n"
    )
    (devices / "sensor.yaml").write_text(
        """
schema: dkoi.device/v1
id: sensor
interval: 1s
telemetry:
  temp:
    type: float
    generator: replay_jsonl
    path: ../recordings/sensor.jsonl
    field: temp
"""
    )

    engine = Engine()
    engine.load_schemas(devices)

    assert engine.devices["sensor"].state["temp"] == 10.0
    engine.tick()
    assert engine.devices["sensor"].state["temp"] == 11.5


def test_project_default_scenario_applies_timeline_steps(tmp_path: Path) -> None:
    devices = tmp_path / "devices"
    scenarios = tmp_path / "scenarios"
    devices.mkdir()
    scenarios.mkdir()
    (devices / "sensor.yaml").write_text(
        """
schema: dkoi.device/v1
id: sensor
interval: 1s
telemetry:
  status:
    type: string
    generator: state_machine
    states: [IDLE, FAULT]
    transitions: {}
    initial: IDLE
"""
    )
    (scenarios / "fault.yaml").write_text(
        """
schema: dkoi.scenario/v1
name: sensor_fault
timeline:
  - at: 1s
    set:
      sensor.status: FAULT
"""
    )
    (tmp_path / "dkoi.yaml").write_text(
        """
schema: dkoi.project/v1
name: scenario-project
runtime:
  tick: 1s
devices:
  path: ./devices
scenarios:
  path: ./scenarios
  default: sensor_fault
"""
    )

    engine = Engine()
    engine.load_path(tmp_path)

    assert engine.devices["sensor"].state["status"] == "IDLE"
    engine.tick()
    assert engine.devices["sensor"].state["status"] == "FAULT"


def test_scenario_assertions_record_pass_and_failure(tmp_path: Path) -> None:
    devices = tmp_path / "devices"
    scenarios = tmp_path / "scenarios"
    devices.mkdir()
    scenarios.mkdir()
    (devices / "sensor.yaml").write_text(
        """
schema: dkoi.device/v1
id: sensor
interval: 1s
telemetry:
  status:
    type: string
    generator: state_machine
    states: [IDLE, FAULT]
    transitions: {}
    initial: IDLE
"""
    )
    (scenarios / "fault.yaml").write_text(
        """
schema: dkoi.scenario/v1
name: sensor_fault
timeline:
  - at: 1s
    set:
      sensor.status: FAULT
assertions:
  - at: 1s
    expect:
      sensor.status: FAULT
  - at: 1s
    expect:
      sensor.status: IDLE
"""
    )
    (tmp_path / "dkoi.yaml").write_text(
        """
schema: dkoi.project/v1
name: assertion-project
runtime:
  tick: 1s
devices:
  path: ./devices
scenarios:
  path: ./scenarios
  default: sensor_fault
"""
    )

    engine = Engine()
    engine.load_path(tmp_path)
    engine.tick()

    assert engine.scenario_assertions_complete() is True
    assert engine.scenario_assertions_passed() is False
    assert [result.passed for result in engine.scenario_assertion_results] == [True, False]
    assert "expected 'IDLE', got 'FAULT'" in engine.scenario_assertion_results[1].failures[0]


def test_scenario_ramp_moves_numeric_target_over_time(tmp_path: Path) -> None:
    devices = tmp_path / "devices"
    scenarios = tmp_path / "scenarios"
    devices.mkdir()
    scenarios.mkdir()
    (devices / "pump.yaml").write_text(
        """
schema: dkoi.device/v1
id: pump
interval: 1s
telemetry:
  pressure:
    type: float
    generator: constant
    value: 0.0
"""
    )
    (scenarios / "ramp.yaml").write_text(
        """
schema: dkoi.scenario/v1
name: pressure_ramp
timeline:
  - at: 1s
    ramp:
      over: 2s
      pump.pressure: 10.0
"""
    )
    (tmp_path / "dkoi.yaml").write_text(
        """
schema: dkoi.project/v1
name: ramp-project
runtime:
  tick: 1s
devices:
  path: ./devices
scenarios:
  path: ./scenarios
  default: pressure_ramp
"""
    )

    engine = Engine()
    engine.load_path(tmp_path)

    engine.tick()
    assert engine.devices["pump"].state["pressure"] == 0.0
    engine.tick()
    assert engine.devices["pump"].state["pressure"] == 5.0
    engine.tick()
    assert engine.devices["pump"].state["pressure"] == 10.0


def test_scenario_spike_restores_original_value_after_duration(tmp_path: Path) -> None:
    devices = tmp_path / "devices"
    scenarios = tmp_path / "scenarios"
    devices.mkdir()
    scenarios.mkdir()
    (devices / "sensor.yaml").write_text(
        """
schema: dkoi.device/v1
id: sensor
interval: 1s
telemetry:
  temperature:
    type: float
    generator: constant
    value: 20.0
"""
    )
    (scenarios / "spike.yaml").write_text(
        """
schema: dkoi.scenario/v1
name: temp_spike
timeline:
  - at: 1s
    spike:
      sensor.temperature:
        value: 96.0
        duration: 2s
"""
    )
    (tmp_path / "dkoi.yaml").write_text(
        """
schema: dkoi.project/v1
name: spike-project
runtime:
  tick: 1s
devices:
  path: ./devices
scenarios:
  path: ./scenarios
  default: temp_spike
"""
    )

    engine = Engine()
    engine.load_path(tmp_path)

    engine.tick()
    assert engine.devices["sensor"].state["temperature"] == 96.0
    engine.tick()
    assert engine.devices["sensor"].state["temperature"] == 96.0
    engine.tick()
    assert engine.devices["sensor"].state["temperature"] == 20.0


def test_scenario_dropout_pauses_device_ticks_then_recovers(tmp_path: Path) -> None:
    devices = tmp_path / "devices"
    scenarios = tmp_path / "scenarios"
    devices.mkdir()
    scenarios.mkdir()
    (devices / "meter.yaml").write_text(
        """
schema: dkoi.device/v1
id: meter
interval: 1s
telemetry:
  pulses:
    type: float
    generator: counter
    start: 0
    step: 1
"""
    )
    (scenarios / "dropout.yaml").write_text(
        """
schema: dkoi.scenario/v1
name: meter_dropout
timeline:
  - at: 1s
    dropout:
      device: meter
      duration: 2s
"""
    )
    (tmp_path / "dkoi.yaml").write_text(
        """
schema: dkoi.project/v1
name: dropout-project
runtime:
  tick: 1s
devices:
  path: ./devices
scenarios:
  path: ./scenarios
  default: meter_dropout
"""
    )

    engine = Engine()
    engine.load_path(tmp_path)

    engine.tick()
    assert engine.devices["meter"].state["pulses"] == 1.0
    engine.tick()
    assert engine.devices["meter"].state["pulses"] == 1.0
    engine.tick()
    assert engine.devices["meter"].state["pulses"] == 1.0
    engine.tick()
    assert engine.devices["meter"].state["pulses"] == 2.0


def test_get_device_returns_none_for_missing(tmp_path: Path) -> None:
    engine = Engine()
    engine.load_schemas(tmp_path)
    assert engine.get_device("nonexistent") is None


def test_invalid_directory_raises() -> None:
    engine = Engine()
    with pytest.raises(NotADirectoryError):
        engine.load_schemas(Path("/nonexistent/path"))


def test_seed_makes_faker_metadata_repeatable(tmp_path: Path) -> None:
    (tmp_path / "dev.yaml").write_text(
        "schema: dkoi.device/v1\nid: d1\ninterval: 1s\nmetadata:\n  serial: faker:ean13\n"
        "telemetry:\n  level:\n    type: float\n    generator: constant\n    value: 1\n"
    )

    def serial(seed: int) -> str:
        engine = Engine()
        engine.load_path(tmp_path)
        engine.seed_random(seed)
        return str(engine.devices["d1"].metadata["serial"])

    assert serial(7) == serial(7)
    assert serial(7) != serial(8)


def test_overlapping_spikes_restore_the_value_from_before_the_first(tmp_path: Path) -> None:
    devices, scenarios = tmp_path / "devices", tmp_path / "scenarios"
    devices.mkdir()
    scenarios.mkdir()
    (devices / "sensor.yaml").write_text(
        "schema: dkoi.device/v1\nid: sensor\ninterval: 1s\n"
        "telemetry:\n  v:\n    type: float\n    generator: constant\n    value: 10.0\n"
    )
    (scenarios / "spikes.yaml").write_text(
        "schema: dkoi.scenario/v1\nname: spikes\ntimeline:\n"
        "  - at: 1s\n    spike:\n      sensor.v: {value: 50, duration: 3s}\n"
        "  - at: 2s\n    spike:\n      sensor.v: {value: 99, duration: 3s}\n"
    )
    (tmp_path / "dkoi.yaml").write_text(
        "schema: dkoi.project/v1\nname: p\nruntime:\n  tick: 1s\ndevices:\n  path: ./devices\n"
        "scenarios:\n  path: ./scenarios\n  default: spikes\n"
    )
    engine = Engine()
    engine.load_path(tmp_path)

    values = [engine.tick()["sensor"]["v"] for _ in range(6)]

    assert values == [50, 99, 99, 99, 10.0, 10.0]
