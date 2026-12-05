---
title: Freeze generated contracts in snapshots
doc_number: DK1A-02-PROC-(10)
handbook: DKOI SIMULATOR HANDBOOK
part: PROCEDURES
section: "2"
subsection: "2.10"
subsystem: CONTRACT SNAPSHOTS
prefix: DKH
doc_type: configuration
profile: software
mode: standard
basic_date: 2026-11-01
change_date: 2026-11-01
applies_to: dkoi 1.0.0
allow_terms:
  - term: dkoi
    reason: product name
related:
  - title: Export the generated contracts
    type: how-to guide
    number: DK1A-02-PROC-(9)
    file: export-contracts.md
  - title: Run a deterministic simulation
    type: how-to guide
    number: DK1A-02-PROC-(5)
    file: run-deterministic-simulation.md
  - title: Check that the adapter contracts agree
    type: how-to guide
    number: DK1A-02-PROC-(11)
    file: test-adapters.md
---

## Before you start {#before}

A snapshot stores a hash of each generated contract. Later, a check regenerates the contracts from the schemas and compares the hashes with the stored ones. You need the following:

- dkoi 1.0.0, installed as described in the handbook page Install dkoi.
- A device folder with the device schemas, such as `devices`.
- Version control for the device folder, so that the developer can commit the snapshot with the schemas.

## Capture a snapshot {#capture}

The `snapshot` command writes one file for each generated contract and a `manifest.json` file with the SHA-256 hash of each contract.

1. Capture a snapshot of the device folder:

   ```command id=snp-capture run="uv run --quiet dkoi snapshot samples/model-a-device --out build/snapshot-check" env="Bash 5.2; dkoi 1.0.0"
   uv run dkoi snapshot devices --out .dkoi/snapshots
   ```

The command writes one file for each of these contracts:

- `openapi.json`
- `asyncapi.json`
- `capabilities.json`
- `protocols.json`
- `modbus.csv`
- `opcua-nodes.json`
- `kafka-topics.json`

It also writes `manifest.json`. The default snapshot folder is `.dkoi/snapshots`.

2. Commit the snapshot folder with the schemas:

   ```command id=snp-commit norun="stages files in the developer's repository" env="Bash 5.2; git"
   git add .dkoi/snapshots
   git commit -m "contracts: snapshot the device folder"
   ```

## Check the snapshot in CI {#ci}

The check regenerates every contract from the current schemas and compares each one with the manifest. A CI job runs the validation first, because a schema that does not validate produces no contracts.

1. Validate the device folder, then check the snapshot:

   ```command id=snp-ci norun="a CI job sequence; the verification section runs the check against the sample folder" env="Bash 5.2; dkoi 1.0.0"
   uv run dkoi validate devices
   uv run dkoi snapshot check devices --out .dkoi/snapshots
   ```

The check prints one row for each artifact, with `PASS` or `FAIL`. It exits with status 1 when any artifact changed, so the CI job fails.

## Update the snapshot after a change {#update}

After an intended change, such as a new device or a renamed field, capture the snapshot again and commit the new files with the schemas. The snapshot then describes the new contracts.

A snapshot does not catch changes in run-time behavior. It compares the generated contracts only. Use the deterministic simulation procedure to check the behavior.

## Verify the configuration {#verify}

The check passes when the schemas match the snapshot. The developer can confirm this with the check on the same folder.

1. Check the device folder against the snapshot:

   ```command id=snp-pass run="uv run --quiet dkoi snapshot check samples/model-a-device --out build/snapshot-check | grep -c PASS" env="Bash 5.2; dkoi 1.0.0"
   uv run dkoi snapshot check devices \
       --out .dkoi/snapshots | grep -c PASS
   ```

   ```output for=snp-pass
   7
   ```

2. Rename a telemetry field, then run the check again. The check reports the artifacts that changed and exits with status 1. The sample command renames `flow_rate` in a copy of the device file, then prints the exit status:

   ```command id=snp-drift run="bash -c 'mkdir -p build/drift && sed s/flow_rate/flow/g samples/model-a-device/pump.yaml > build/drift/pump.yaml && uv run --quiet dkoi snapshot check build/drift --out build/snapshot-check > /dev/null; echo $?'" exit=0 env="Bash 5.2; dkoi 1.0.0"
   uv run dkoi snapshot check devices \
       --out .dkoi/snapshots > /dev/null
   echo $?
   ```

   ```output for=snp-drift
   1
   ```

   Find the five `FAIL` artifacts. Each one contains the name `flow_rate`:

   - `asyncapi.json`
   - `kafka-topics.json`
   - `modbus.csv`
   - `opcua-nodes.json`
   - `protocols.json`

   Since 1.3, the check also prints a unified diff of each changed artifact, at most 50 lines each, so the renamed lines show without opening the files.

3. When you made the change on purpose, accept it:

   ```command id=snp-update norun="rewrites the committed snapshot" env="Bash 5.2; dkoi 1.3"
   uv run dkoi snapshot update devices --out .dkoi/snapshots
   ```

   Commit the rewritten snapshot with the schema change.

## Error messages {#errors}

[](#tab-errors) lists the messages of the snapshot commands.

::: table {#tab-errors kind=errors}
Snapshot messages
| Message | Cause | Effect | Fix |
|---|---|---|---|
| `snapshot manifest not found at .dkoi/snapshots/manifest.json` | The check runs before a capture, or the `--out` path differs from the capture | The command exits with status 1 | Capture a snapshot first, and use the same `--out` path in the check |
| `Invalid value: 'bogus' does not exist` | The target folder is not there | The command exits with status 2 | Give the path to the device folder |
| `FAIL` on one or more artifacts | A schema change altered a generated contract | The check exits with status 1 | Review the change; if the developer intends it, capture the snapshot again and commit it |
:::
