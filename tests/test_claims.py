"""Every claim in the README and the handbook that names a test must name a test that exists.

The README tags a claim with an HTML comment right after it, which GitHub does not show:

    <!-- claim: tests/test_engine.py::test_project_runtime_seed_makes_ticks_repeatable -->

The handbook pages are built to HTML and PDF by a renderer that prints HTML comments as text, so their
claims live in docs/claims.yaml instead: the page, the sentence as the page prints it, and the test.
Deleting or renaming the test, or rewording the sentence, then fails this check, so a claim cannot
outlive its proof, and a proof cannot quietly back a sentence that changed.
"""

import ast
import re
import subprocess
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
CLAIM = re.compile(r"<!--\s*claim:\s*(?P<file>[\w./-]+\.py)::(?P<test>\w+)\s*-->")


def find_claims(text: str) -> list[tuple[str, str]]:
    return [(m.group("file"), m.group("test")) for m in CLAIM.finditer(text)]


def missing_tests(claims: list[tuple[str, str]], root: Path) -> list[str]:
    missing = []
    for file, test in claims:
        path = root / file
        if not path.is_file():
            missing.append(f"{file}::{test} (no such file)")
            continue
        names = {
            node.name
            for node in ast.walk(ast.parse(path.read_text()))
            if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef)
        }
        if test not in names:
            missing.append(f"{file}::{test}")
    return missing


def _documents() -> list[Path]:
    tracked = subprocess.run(
        ["git", "ls-files", "*.md"], cwd=ROOT, capture_output=True, text=True, check=True
    ).stdout.splitlines()
    return [ROOT / path for path in tracked]


def _registry() -> dict[str, list[dict[str, str]]]:
    registry: dict[str, list[dict[str, str]]] = yaml.safe_load((ROOT / "docs" / "claims.yaml").read_text())
    return registry


def _flat(text: str) -> str:
    return " ".join(text.split())


def test_every_tagged_claim_names_a_test_that_exists() -> None:
    claims = [claim for doc in _documents() for claim in find_claims(doc.read_text())]
    for entries in _registry().values():
        for entry in entries:
            file, test = entry["test"].split("::")
            claims.append((file, test))
    assert len(claims) >= 50, "the README and the handbook should carry their claims"
    assert missing_tests(claims, ROOT) == []


def test_each_registered_claim_is_still_on_its_page() -> None:
    short = [
        f"{page}: {entry['test']}"
        for page, entries in _registry().items()
        for entry in entries
        if len(entry["text"]) < 20
    ]
    assert short == [], "a claim text this short matches almost any page"
    gone = [
        f"{page}: {entry['text']}"
        for page, entries in _registry().items()
        for entry in entries
        if _flat(entry["text"]) not in _flat((ROOT / page).read_text())
    ]
    assert gone == []


def test_no_handbook_page_prints_a_claim_tag() -> None:
    tagged = [str(doc.relative_to(ROOT)) for doc in _documents() if doc.parts[-2:] != ("dkoi", "README.md")]
    tagged = [name for name in tagged if name.startswith("docs/") and "<!-- claim" in (ROOT / name).read_text()]
    assert tagged == []


def test_the_check_fails_when_a_tagged_test_is_gone(tmp_path: Path) -> None:
    (tmp_path / "tests").mkdir()
    (tmp_path / "tests" / "test_a.py").write_text("def test_kept() -> None:\n    pass\n")
    text = "Kept.<!-- claim: tests/test_a.py::test_kept --> Gone.<!-- claim: tests/test_a.py::test_deleted -->"
    assert missing_tests(find_claims(text), tmp_path) == ["tests/test_a.py::test_deleted"]
