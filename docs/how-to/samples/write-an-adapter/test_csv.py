from pathlib import Path

from dkoi.plugins import Engine
from dkoi_csv import CsvAdapter


def test_writes_one_row_per_field(tmp_path: Path) -> None:
    engine = Engine()
    engine.load_path(Path(__file__).parent / "devices")
    adapter = CsvAdapter(engine, tmp_path / "out.csv")
    adapter.write_once()
    rows = (tmp_path / "out.csv").read_text().splitlines()
    assert [row.split(",")[2] for row in rows] == [
        "pressure",
        "vibration",
        "running",
        "motor_load",
    ]
