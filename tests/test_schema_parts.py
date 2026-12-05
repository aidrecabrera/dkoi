from pathlib import Path

from dkoi.core.engine import Engine

ROOT = Path(__file__).resolve().parents[1]


def test_readme_schema_parts_example_loads() -> None:
    """The README figure of the six schema parts shows this file; it must stay a valid device."""
    engine = Engine()
    engine.load_schemas(ROOT / "docs/tools/schema-parts")
    assert engine.get_device("pump_01") is not None
