from importlib.metadata import version
import shutil
import sys
import subprocess
import os
from pathlib import Path
from typing import Any
import json

import click
import pytest
from typer.testing import CliRunner

from dkoi.core.schema import ProjectConfig
from dkoi.shell.cli import app
from dkoi.shell.cli.root import parse_tick_option
from dkoi.shell.transports import resolve_mqtt_settings

runner = CliRunner()


def test_cli_version_flag() -> None:
    r = runner.invoke(app, ["--version"])
    assert r.exit_code == 0
    assert r.stdout.strip() == version("dkoi")
    r2 = runner.invoke(app, ["-V"])
    assert r2.exit_code == 0
    assert r2.stdout.strip() == version("dkoi")


def test_cli_version_command() -> None:
    r = runner.invoke(app, ["version"])
    assert r.exit_code == 0
    assert r.stdout.strip() == version("dkoi")


def test_cli_bare_shows_help() -> None:
    r = runner.invoke(app, [])
    assert r.exit_code == 0
    assert "serve" in r.stdout
    assert "completion" in r.stdout
    assert "plugins" in r.stdout


def test_cli_serve_help() -> None:
    r = runner.invoke(app, ["serve", "--help"])
    assert r.exit_code == 0
    # typer forces styled help on CI (GITHUB_ACTIONS), and the escape codes split option names.
    out = click.unstyle(r.stdout)
    assert "PROJECT_PATH" in out
    assert "--seed" in out
    assert "--tick" in out
    assert "--mqtt" in out
    assert "MQTT topic prefix" in out
    assert "MQTT telemetry" in out
    assert "--mqtt-qos" in out
    assert "--file-output" in out
    assert "--webhook" in out
    assert "--metrics" in out


def test_cli_parse_tick_option() -> None:
    assert parse_tick_option("250ms") == 0.25
    assert parse_tick_option("1s") == 1.0


def test_cli_plugins_lists_builtin_generators() -> None:
    r = runner.invoke(app, ["plugins"])

    assert r.exit_code == 0
    assert "generator" in r.stdout
    assert "formula" in r.stdout


def test_cli_profiles_lists_builtin_profiles() -> None:
    r = runner.invoke(app, ["profiles"])

    assert r.exit_code == 0
    assert "industrial" in r.stdout
    assert "transports=mqtt+modbus+opcua+rest+websocket" in r.stdout
    assert "load-test" in r.stdout


def test_cli_resolve_mqtt_settings_from_project() -> None:
    project_data: dict[str, Any] = {
        "schema": "dkoi.project/v1",
        "name": "mqtt-project",
        "transports": {
            "mqtt": {
                "enabled": True,
                "url": "mqtt://broker.example:1884",
                "topic_prefix": "plant/a",
                "telemetry_topic": "{prefix}/{site}/{device}/telemetry",
                "qos": 1,
                "retain": True,
                "format": "msgpack",
            }
        },
    }
    project = ProjectConfig(**project_data)

    settings = resolve_mqtt_settings(
        project=project,
        mqtt_url=None,
        mqtt_host=None,
        mqtt_port=1883,
        fmt=None,
        topic_prefix=None,
        telemetry_topic_template=None,
        qos=None,
        retain=None,
    )

    assert settings is not None
    assert settings.host == "broker.example"
    assert settings.port == 1884
    assert settings.topic_prefix == "plant/a"
    assert settings.telemetry_topic_template == "{prefix}/{site}/{device}/telemetry"
    assert settings.qos == 1
    assert settings.retain is True
    assert settings.fmt == "msgpack"


def test_cli_mqtt_option_overrides_project_mqtt_settings() -> None:
    project_data: dict[str, Any] = {
        "schema": "dkoi.project/v1",
        "name": "mqtt-project",
        "transports": {"mqtt": {"enabled": True, "url": "mqtt://broker.example:1884", "qos": 1}},
    }
    project = ProjectConfig(**project_data)

    settings = resolve_mqtt_settings(
        project=project,
        mqtt_url="override.example:1885",
        mqtt_host=None,
        mqtt_port=1883,
        fmt="cbor",
        topic_prefix="override",
        telemetry_topic_template="{prefix}/{device}/state",
        qos=2,
        retain=False,
    )

    assert settings is not None
    assert settings.host == "override.example"
    assert settings.port == 1885
    assert settings.topic_prefix == "override"
    assert settings.telemetry_topic_template == "{prefix}/{device}/state"
    assert settings.qos == 2
    assert settings.retain is False
    assert settings.fmt == "cbor"


def test_cli_validate_success(tmp_path: Path) -> None:
    (tmp_path / "device.yaml").write_text(
        """
id: sensor
interval: 1.0
telemetry:
  temp:
    type: float
    generator: constant
    value: 10.0
controls: {}
metadata: {}
"""
    )

    r = runner.invoke(app, ["validate", str(tmp_path)])

    assert r.exit_code == 0
    assert "validated 1 device schema" in r.stdout


def test_cli_validate_failure(tmp_path: Path) -> None:
    (tmp_path / "device.yaml").write_text(
        """
id: sensor
interval: 1.0
telemetry:
  temp:
    type: float
    generator: constant
    value: 10.0
controls:
  bad:
    type: float
    target: missing.target
metadata: {}
"""
    )

    r = runner.invoke(app, ["validate", str(tmp_path)])

    assert r.exit_code == 1
    assert "unknown telemetry target" in r.stdout


def test_cli_step_passes_scenario_assertions(tmp_path: Path) -> None:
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
"""
    )
    (tmp_path / "dkoi.yaml").write_text(
        """
schema: dkoi.project/v1
name: step-project
runtime:
  tick: 1s
devices:
  path: ./devices
scenarios:
  path: ./scenarios
  default: sensor_fault
"""
    )

    r = runner.invoke(app, ["step", str(tmp_path), "--ticks", "1"])

    assert r.exit_code == 0
    assert "PASS" in r.stdout
    assert "OK" in r.stdout


def test_cli_step_fails_scenario_assertions(tmp_path: Path) -> None:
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
    generator: constant
    value: IDLE
"""
    )
    (scenarios / "fault.yaml").write_text(
        """
schema: dkoi.scenario/v1
name: sensor_fault
assertions:
  - at: 1s
    expect:
      sensor.status: FAULT
"""
    )
    (tmp_path / "dkoi.yaml").write_text(
        """
schema: dkoi.project/v1
name: step-project
runtime:
  tick: 1s
devices:
  path: ./devices
scenarios:
  path: ./scenarios
  default: sensor_fault
"""
    )

    r = runner.invoke(app, ["step", str(tmp_path), "--ticks", "1"])

    assert r.exit_code == 1
    assert "FAIL" in r.stdout
    assert "expected 'FAULT', got 'IDLE'" in r.stdout


def test_cli_export_asyncapi(tmp_path: Path) -> None:
    (tmp_path / "device.yaml").write_text(
        """
id: sensor
interval: 1.0
telemetry:
  temp:
    type: float
    generator: constant
    value: 10.0
controls: {}
metadata: {}
"""
    )

    r = runner.invoke(app, ["export", "asyncapi", str(tmp_path)])

    assert r.exit_code == 0
    body = json.loads(r.stdout)
    assert body["asyncapi"] == "2.6.0"
    assert "dkoi/{deviceId}/telemetry" in body["channels"]


def test_cli_export_openapi(tmp_path: Path) -> None:
    (tmp_path / "device.yaml").write_text(
        """
id: sensor
interval: 1.0
telemetry:
  temp:
    type: float
    generator: constant
    value: 10.0
controls: {}
metadata: {}
"""
    )

    r = runner.invoke(app, ["export", "openapi", str(tmp_path)])

    assert r.exit_code == 0
    body = json.loads(r.stdout)
    assert body["info"]["title"] == "dkoi"
    assert "/devices" in body["paths"]


def test_cli_export_modbus_map(tmp_path: Path) -> None:
    (tmp_path / "device.yaml").write_text(
        """
id: sensor
interval: 1.0
telemetry:
  temp:
    type: float
    generator: constant
    value: 10.0
controls: {}
metadata: {}
"""
    )

    r = runner.invoke(app, ["export", "modbus-map", str(tmp_path)])

    assert r.exit_code == 0
    assert "device,name,path,kind,table,address,data_type,unit,access" in r.stdout
    assert "sensor,temp,sensor.temp,telemetry,input_register,30001,float,,read" in r.stdout


def test_cli_export_kafka_topics(tmp_path: Path) -> None:
    (tmp_path / "device.yaml").write_text(
        """
id: sensor
interval: 1.0
telemetry:
  temp:
    type: float
    generator: constant
    value: 10.0
controls: {}
metadata: {}
"""
    )

    r = runner.invoke(
        app,
        ["export", "kafka-topics", str(tmp_path), "--topic-prefix", "plant.sim", "--payload-format", "msgpack"],
    )

    assert r.exit_code == 0
    body = json.loads(r.stdout)
    assert body[0]["name"] == "plant.sim.sensor.telemetry"
    assert body[0]["payload_format"] == "msgpack"
    assert body[0]["fields"] == ["temp"]


def test_cli_export_opcua_nodes(tmp_path: Path) -> None:
    (tmp_path / "device.yaml").write_text(
        """
id: sensor
interval: 1.0
telemetry:
  temp:
    type: float
    generator: constant
    value: 10.0
controls: {}
metadata: {}
"""
    )

    r = runner.invoke(app, ["export", "opcua-nodes", str(tmp_path), "--namespace", "urn:test"])

    assert r.exit_code == 0
    body = json.loads(r.stdout)
    assert body[0]["node_id"] == "nsu=urn:test;s=dkoi"
    assert any(node["path"] == "dkoi/sensor/Telemetry/temp" for node in body)


def test_cli_export_influx_lines(tmp_path: Path) -> None:
    (tmp_path / "device.yaml").write_text(
        """
id: sensor
site: lab
interval: 1.0
telemetry:
  temp:
    type: float
    generator: constant
    value: 10.0
  running:
    type: bool
    generator: constant
    value: true
controls: {}
metadata: {}
"""
    )

    r = runner.invoke(app, ["export", "influx-lines", str(tmp_path), "--measurement", "plant telemetry"])

    assert r.exit_code == 0
    assert r.stdout.startswith("plant\\ telemetry,device=sensor,site=lab ")
    assert "running=true" in r.stdout
    assert "temp=10.0" in r.stdout


def test_cli_docs_writes_contract_bundle(tmp_path: Path) -> None:
    (tmp_path / "device.yaml").write_text(
        """
id: sensor
interval: 1.0
telemetry:
  temp:
    type: float
    generator: constant
    value: 10.0
controls: {}
metadata: {}
"""
    )
    output = tmp_path / "docs"

    r = runner.invoke(app, ["docs", str(tmp_path), "--out", str(output)])

    assert r.exit_code == 0
    assert "wrote 9 contract artifact" in r.stdout
    assert json.loads((output / "openapi.json").read_text())["info"]["title"] == "dkoi"
    assert json.loads((output / "asyncapi.json").read_text())["asyncapi"] == "2.6.0"
    assert json.loads((output / "capabilities.json").read_text())["schemaVersion"] == "dkoi.project/v1"
    assert json.loads((output / "protocols.json").read_text())["devices"][0]["deviceId"] == "sensor"
    assert "sensor,temp,sensor.temp" in (output / "modbus.csv").read_text()
    assert json.loads((output / "opcua-nodes.json").read_text())[0]["path"] == "dkoi"
    assert json.loads((output / "kafka-topics.json").read_text())[0]["name"] == "dkoi.sensor.telemetry"
    assert "dkoi_telemetry,device=sensor" in (output / "influx-lines.lp").read_text()
    assert "Devices: 1" in (output / "README.md").read_text()


def test_cli_test_adapters_reports_conformance(tmp_path: Path) -> None:
    (tmp_path / "device.yaml").write_text(
        """
id: sensor
interval: 1.0
telemetry:
  temp:
    type: float
    generator: constant
    value: 10.0
controls: {}
metadata: {}
"""
    )

    r = runner.invoke(app, ["test-adapters", str(tmp_path)])

    assert r.exit_code == 0
    assert "adapter conformance" in r.stdout
    assert "PASS" in r.stdout
    assert "openapi" in r.stdout
    assert "asyncapi" in r.stdout


def test_cli_snapshot_create_and_check(tmp_path: Path) -> None:
    schema = tmp_path / "device.yaml"
    schema.write_text(
        """
id: sensor
interval: 1.0
telemetry:
  temp:
    type: float
    generator: constant
    value: 10.0
controls: {}
metadata: {}
"""
    )
    snapshot = tmp_path / "snapshot"

    create = runner.invoke(app, ["snapshot", str(tmp_path), "--out", str(snapshot)])
    check = runner.invoke(app, ["snapshot", "check", str(tmp_path), "--out", str(snapshot)])

    assert create.exit_code == 0
    assert "snapshot artifact" in create.stdout
    assert (snapshot / "manifest.json").is_file()
    assert (snapshot / "openapi.json").is_file()
    assert check.exit_code == 0
    assert "contract snapshot" in check.stdout
    assert "PASS" in check.stdout

    schema.write_text(
        """
id: sensor
interval: 1.0
telemetry:
  temp:
    type: float
    generator: constant
    value: 10.0
  humidity:
    type: float
    generator: constant
    value: 45.0
controls: {}
metadata: {}
"""
    )
    changed = runner.invoke(app, ["snapshot", "check", str(tmp_path), "--out", str(snapshot)])

    assert changed.exit_code == 1
    assert "generated artifact changed" in changed.stdout


def test_the_bash_completion_script_completes_commands_in_bash() -> None:
    """Source the script in a real bash and ask it to complete, as a terminal does."""
    bash = shutil.which("bash")
    dkoi = Path(sys.executable).parent / "dkoi"
    if bash is None or not dkoi.exists():
        pytest.skip("needs bash and the dkoi script")
    script = runner.invoke(app, ["completion", "bash"]).stdout
    probe = (
        f"{script}\n"
        'COMP_WORDS=(dkoi exp); COMP_CWORD=1; _dkoi_completion dkoi; echo "${COMPREPLY[@]}"\n'
        'COMP_WORDS=(dkoi export modbus); COMP_CWORD=2; _dkoi_completion dkoi; echo "${COMPREPLY[@]}"\n'
    )
    env = os.environ | {"PATH": f"{dkoi.parent}{os.pathsep}{os.environ['PATH']}"}
    result = subprocess.run([bash, "-c", probe], capture_output=True, text=True, env=env, timeout=60)
    assert result.stdout.split("\n")[:2] == ["export", "modbus-map"], result.stderr


def test_cli_completion_rejects_unknown_shell() -> None:
    r = runner.invoke(app, ["completion", "pwsh"])
    assert r.exit_code != 0


def test_validate_prints_github_annotations_on_the_line_of_each_problem(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    (tmp_path / "pump.yaml").write_text(
        "schema: dkoi.device/v1\nid: p\ninterval: 1s\ntelemetry:\n  flow:\n    type: float\n    generator: random_wlk\n"
    )
    monkeypatch.chdir(tmp_path)
    result = runner.invoke(app, ["validate", ".", "--format", "github"])
    assert result.exit_code == 1
    assert result.stdout.splitlines()[0] == (
        "::error file=pump.yaml,line=7,col=5,title=dkoi validate::telemetry.flow.generator: unknown generator 'random_wlk'"
    )
