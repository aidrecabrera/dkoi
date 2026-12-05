out=$(mktemp -d)
cd "$out" || exit 1
uv run --quiet --project "$OLDPWD" dkoi docs "$OLDPWD/samples/export-contracts/devices" --out contracts
ls contracts
rm -rf "$out"
