from pathlib import Path

PROJECT = """\
schema: dkoi.project/v1
name: {name}
runtime:
  tick: 0.1s
  seed: 1
validation: strict
transports:
  rest:
    host: 127.0.0.1            # this machine only; set 0.0.0.0 and DKOI_API_TOKEN to share it
    port: 8000
  modbus:
    enabled: true
    host: 127.0.0.1
    port: 5020
    units: per_device          # each device answers on its own unit id
  mqtt:
    enabled: false             # set true and a url to publish telemetry
    url: mqtt://localhost:1883
    status: true               # write results, an online/offline status and alarm events
"""

DEVICE = """\
schema: dkoi.device/v1
id: pump_01
kind: pump
interval: 1s
telemetry:
  pressure_setpoint:
    type: float
    unit: bar
    generator: constant
    value: 6
  pressure:
    type: float
    unit: bar
    generator: first_order
    input: $.pressure_setpoint
    tau: 4
  running:
    type: bool
    generator: constant
    value: true
controls:
  set_pressure:
    type: float
    min: 0
    max: 12
    target: pressure_setpoint.value
alarms:
  high_pressure:
    condition: pressure > 10
    severity: high
    deadband: 0.5
    on_delay: 2s
"""

SCENARIO = """\
schema: dkoi.scenario/v1
name: overpressure_raises_the_alarm
timeline:
  - name: surge
    at: 5s
    set:
      pump_01.pressure_setpoint.value: 11.5
assertions:
  - during: [1s, 4s]
    expect:
      pump_01.alarms.high_pressure.active: false
  - within: 15s
    after: surge
    expect:
      pump_01.alarms.high_pressure.active: true
"""

WORKFLOW = """\
name: dkoi
on:
  pull_request:
  push:
    branches: [main]
jobs:
  dkoi:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - uses: aidrecabrera/dkoi@v{version}
        with:
          path: .
          test: "true"
"""


def scaffold(folder: Path, name: str, version: str, force: bool = False) -> list[Path]:
    """Write the project files; refuse to overwrite one unless force. Returns the files written."""
    files = {
        folder / "dkoi.yaml": PROJECT.format(name=name),
        folder / "devices" / "pump_01.yaml": DEVICE,
        folder / "scenarios" / "overpressure.yaml": SCENARIO,
        folder / ".github" / "workflows" / "dkoi.yml": WORKFLOW.format(version=version),
    }
    existing = [path for path in files if path.exists()]
    if existing and not force:
        raise FileExistsError(", ".join(str(path) for path in existing))
    for path, text in files.items():
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    return list(files)
