cd samples/write-an-adapter || exit 1
PYTHONPATH=. uv run --quiet --project "$(git rev-parse --show-toplevel)" pytest -q -p no:cacheprovider test_csv.py | grep -o '[0-9]* passed'
