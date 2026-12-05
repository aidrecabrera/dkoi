cd samples/write-an-adapter || exit 1
out=$(mktemp -d)
PYTHONPATH=. uv run --quiet --project "$(git rev-parse --show-toplevel)" python run.py devices "$out/telemetry.csv" 2.5
cut -d, -f2,3 "$out/telemetry.csv" | sort | uniq -c
rm -rf "$out"
