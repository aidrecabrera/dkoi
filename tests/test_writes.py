from pathlib import Path
from typing import Any

from typer.testing import CliRunner

from dkoi.core.engine import Engine
from dkoi.core.plugins import default_registry
from dkoi.shell.cli import app

WRITABLE = {
    "random_walk": {"current"},
    "target_walk": {"current", "target"},
    "counter": {"current", "step"},
    "sine_wave": {"active"},
    "sawtooth": {"current", "period"},
    "square_wave": {"current"},
    "noise": {"current"},
    "boolean_flap": {"current"},
    "spike": {"current", "trigger"},
    "dropout": {"current", "drop"},
    "schedule": {"current"},
    "state_machine": {"current"},
    "constant": {"current", "value"},
    "formula": {"current"},
    "replay_csv": {"current"},
    "replay_jsonl": {"current"},
}


MINIMAL = {
    "random_walk": {"min": 0, "max": 10, "step": 1},
    "target_walk": {"min": 0, "max": 10, "speed": 1},
    "counter": {},
    "sine_wave": {"amplitude": 1, "frequency": 0.1},
    "sawtooth": {},
    "square_wave": {},
    "noise": {},
    "boolean_flap": {},
    "spike": {},
    "dropout": {},
    "schedule": {"events": [{"at": 0, "value": 1}]},
    "state_machine": {"states": ["A", "B"], "transitions": {}},
    "constant": {"value": 1},
    "formula": {"expression": "1"},
}
LENIENT = {"constant", "state_machine"}


def test_a_plugin_generator_without_a_writable_set_takes_any_write(tmp_path: Path) -> None:
    class Plain:
        def __init__(self) -> None:
            self.current: Any = 0
            self.seen: list[str] = []

        def tick(self, _step: float) -> Any:
            return self.current

        def mutate(self, attribute: str, value: Any) -> None:
            self.seen.append(attribute)
            self.current = value

    default_registry().register_generator("test_plain", Plain)
    (tmp_path / "d.yaml").write_text(
        "id: d\ninterval: 1\ntelemetry:\n  v: {type: float, generator: test_plain}\n"
        "controls:\n  c: {type: float, targets: v.anything}\n"
    )
    result = CliRunner().invoke(app, ["validate", str(tmp_path), "--strict"])
    assert result.exit_code == 0, result.stdout
    engine = Engine()
    engine.load_schemas(tmp_path)
    engine.devices["d"].apply_control("c", 4.0)
    assert engine.devices["d"].state["v"] == 4.0
