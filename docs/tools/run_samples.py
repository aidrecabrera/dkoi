import argparse
import difflib
import os
import re
import shlex
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
FENCE = re.compile(r"^```(command|output) (.*)$")
TIMEOUT = 180


@dataclass
class Sample:
    page: Path
    id: str
    run: str
    exit: int
    line: int


def _attributes(text: str) -> dict[str, str]:
    lexer = shlex.shlex(text, posix=True)
    lexer.whitespace_split = True
    lexer.commenters = ""
    return dict(token.split("=", 1) for token in lexer if "=" in token)


def parse(page: Path) -> tuple[list[Sample], dict[str, tuple[int, int, str]]]:
    """The samples of a page, and each output fence as (first line, last line, text)."""
    lines = page.read_text(encoding="utf-8").splitlines()
    samples, outputs = [], {}
    index = 0
    while index < len(lines):
        match = FENCE.match(lines[index].strip())
        if not match:
            index += 1
            continue
        kind, attrs = match.group(1), _attributes(match.group(2))
        end = index + 1
        while end < len(lines) and lines[end].strip() != "```":
            end += 1
        if kind == "command" and "run" in attrs:
            samples.append(Sample(page, attrs["id"], attrs["run"], int(attrs.get("exit", "0")), index + 1))
        elif kind == "output" and "for" in attrs:
            indent = len(lines[index]) - len(lines[index].lstrip())
            body = "\n".join(line[indent:] for line in lines[index + 1 : end])
            outputs[attrs["for"]] = (index + 1, end, body)
        index = end + 1
    return samples, outputs


def _show(page: Path) -> str:
    return str(page.relative_to(ROOT)) if page.is_relative_to(ROOT) else str(page)


def _normal(text: str) -> str:
    return "\n".join(line.rstrip() for line in text.strip("\n").splitlines())


def run(sample: Sample) -> subprocess.CompletedProcess[str]:
    env = os.environ | {"COLUMNS": "200", "NO_COLOR": "1", "TERM": "dumb"}
    return subprocess.run(
        ["bash", "-c", sample.run],
        cwd=sample.page.parent,
        capture_output=True,
        text=True,
        timeout=TIMEOUT,
        env=env,
    )


def pages(arguments: list[str]) -> list[Path]:
    if arguments:
        return [Path(argument).resolve() for argument in arguments]
    tracked = subprocess.run(
        ["git", "ls-files", "docs/*.md", "*.md"], cwd=ROOT, capture_output=True, text=True, check=True
    )
    return sorted({ROOT / name for name in tracked.stdout.split() if "/out/" not in name and "/build/" not in name})


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("pages", nargs="*")
    parser.add_argument("--update", action="store_true", help="rewrite each output fence with the actual output")
    options = parser.parse_args()

    failed = 0
    count = 0
    for page in pages(options.pages):
        samples, outputs = parse(page)
        replacements: dict[str, str] = {}
        for sample in samples:
            count += 1
            where = f"{_show(page)}:{sample.line} ({sample.id})"
            try:
                result = run(sample)
            except subprocess.TimeoutExpired:
                print(f"FAIL {where}: no result after {TIMEOUT} s")
                failed += 1
                continue
            problems = []
            if result.returncode != sample.exit:
                problems.append(f"exit status {result.returncode}, expected {sample.exit}\n{result.stderr[-2000:]}")
            if sample.id in outputs:
                expected, actual = _normal(outputs[sample.id][2]), _normal(result.stdout)
                if expected != actual:
                    if options.update and result.returncode == sample.exit:
                        replacements[sample.id] = actual
                    else:
                        diff = difflib.unified_diff(
                            expected.splitlines(), actual.splitlines(), "documented", "printed", lineterm=""
                        )
                        problems.append("\n".join(diff))
            if problems:
                failed += 1
                print(f"FAIL {where}")
                for problem in problems:
                    print("    " + problem.replace("\n", "\n    "))
        if replacements:
            _rewrite(page, outputs, replacements)
            print(f"updated {len(replacements)} output(s) in {_show(page)}")
    print(f"{count - failed} of {count} samples passed")
    return 1 if failed else 0


def _rewrite(page: Path, outputs: dict[str, tuple[int, int, str]], replacements: dict[str, str]) -> None:
    lines = page.read_text(encoding="utf-8").splitlines()
    for sample_id in sorted(replacements, key=lambda key: -outputs[key][0]):
        first, end, _ = outputs[sample_id]
        indent = lines[first - 1][: len(lines[first - 1]) - len(lines[first - 1].lstrip())]
        lines[first:end] = [indent + line if line else line for line in replacements[sample_id].splitlines()]
    page.write_text("\n".join(lines) + "\n", encoding="utf-8")


if __name__ == "__main__":
    sys.exit(main())
