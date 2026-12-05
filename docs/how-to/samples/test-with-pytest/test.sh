# Run the sample test from the repository root, where examples/sut is, and print the count.
cd "$(git rev-parse --show-toplevel)" || exit 1
uv run --quiet pytest -q -p no:cacheprovider docs/how-to/samples/test-with-pytest/test_overpressure.py \
    | grep -o '[0-9]* passed'
