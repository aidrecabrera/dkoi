from pathlib import Path

from dkoi.core.asyncapi import build_asyncapi_document
from dkoi.core.device import coerce_declared
from dkoi.core.engine import Engine
from dkoi.core.payload_schema import schema_errors
from dkoi.shell.conformance import run_runtime_conformance

FIXTURE = """
id: plc
interval: 0.1
telemetry:
  count:
    type: int
    generator: counter
    step: 0.7
  link:
    type: float
    generator: dropout
    normal: 1.5
    probability: 2
    duration: 0.3
  held:
    type: float
    generator: dropout
    normal: 2.5
    probability: 2
    duration: 0.3
    on_missing: hold
  sparse:
    type: float
    generator: dropout
    normal: 3.5
    probability: 2
    duration: 0.3
    on_missing: omit
"""


def _engine(tmp_path: Path, text: str = FIXTURE) -> Engine:
    (tmp_path / "plc.yaml").write_text(text)
    engine = Engine()
    engine.load_schemas(tmp_path)
    engine.seed_random(1)
    return engine


def test_int_fields_are_rounded_half_away_from_zero() -> None:
    assert [coerce_declared("int", v) for v in (0.5, 1.5, 2.4, -0.5, -2.6)] == [1, 2, 2, -1, -3]
    assert coerce_declared("bool", 1) is True and coerce_declared("string", 3) == "3"


def test_every_runtime_payload_matches_the_contract(tmp_path: Path) -> None:
    findings = run_runtime_conformance(_engine(tmp_path), 2000)
    assert findings and all(finding.passed for finding in findings), [f for f in findings if not f.passed][:3]


def test_on_missing_shapes_the_payload_and_the_contract(tmp_path: Path) -> None:
    engine = _engine(tmp_path)
    schema = build_asyncapi_document(engine)["components"]["schemas"]["PlcTelemetryPayload"]
    assert schema["properties"]["link"]["type"] == ["number", "null"]
    assert schema["properties"]["held"]["type"] == "number"
    assert "sparse" not in schema["required"]
    seen_none = seen_omitted = False
    for _ in range(500):
        state = engine.tick()["plc"]
        seen_none |= state["link"] is None
        seen_omitted |= "sparse" not in state
        assert state["held"] == 2.5
        assert isinstance(state["count"], int)
    assert seen_none and seen_omitted


def test_a_value_of_the_wrong_type_is_reported(tmp_path: Path) -> None:
    engine = _engine(
        tmp_path, "device: plc\ninterval: 0.1\ntelemetry:\n  count: {type: int, generator: constant, value: x}\n"
    )
    findings = run_runtime_conformance(engine, 3)
    payload_findings = [f for f in findings if f.surface != "runtime websocket events"]
    assert payload_findings and not any(f.passed for f in payload_findings)
    assert "'x' is not of type integer" in payload_findings[0].message
    assert schema_errors(1.5, {"type": "integer"}) == ["$: 1.5 is not of type integer"]
