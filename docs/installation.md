---
title: Install dkoi
doc_number: DK1A-01-INST-(1)
handbook: DKOI SIMULATOR HANDBOOK
part: GETTING STARTED
section: "1"
subsection: "1.1"
subsystem: INSTALLATION
prefix: DKS
doc_type: installation
profile: software
mode: standard
basic_date: 2026-11-01
change_date: 2026-11-01
applies_to: dkoi 1.0.0
allow_terms:
  - term: dkoi
    reason: product name
  - term: Docker
    reason: container runtime named in the install steps
related:
  - title: Run the bundled device fleet
    type: tutorial
    number: DK1A-01-TUT-(2)
    file: quickstart.md
---

## Before you start {#before}

dkoi runs on Python 3.12 or later. Install it from a clone of the project, with uv or with pip. Docker is optional and needed only for [](#docker).

You need the following:

- Python 3.12 or later. Check the version with `python3 --version`.
- Git, to clone the project from `https://github.com/aidrecabrera/dkoi`.
- uv, the recommended tool, or pip.
- Docker with the Compose plugin, only for the container path.

## Install with uv {#uv}

uv creates a virtual environment in the dkoi folder and installs the versions locked in `uv.lock`.

1. Clone the project and change into its folder:

   ```command id=inst-clone norun="clones from GitHub; the build does not fetch the project" env="Bash 5.2; git"
   git clone https://github.com/aidrecabrera/dkoi
   cd dkoi || exit
   ```

2. Install the runtime and all extras:

   ```command id=inst-uv run="uv sync --all-extras" env="Bash 5.2; uv 0.11; dkoi 1.0.0"
   uv sync --all-extras
   ```

The `dev` extra adds pytest, mypy, ruff and httpx. The test and lint commands need them. The `opcua` extra adds the OPC UA server, and the `kafka` extra adds the Kafka adapter. The simulator runs without the extras. `uv sync` removes each extra that its command does not name, so a later `uv sync --extra dev` removes the OPC UA server and the Kafka adapter.

## Install with pip {#pip}

pip installs dkoi into a virtual environment that you create.

1. In the dkoi folder, create a virtual environment:

   ```command id=inst-venv norun="creates a virtual environment; the build does not change the page folder" env="Bash 5.2; Python 3.13"
   python3 -m venv .venv
   ```

2. Install the package in editable mode with all extras:

   ```command id=inst-pip norun="installs into the virtual environment of step 1; the build does not install" env="Bash 5.2; Python 3.13"
   .venv/bin/pip install -e ".[dev,opcua,kafka]"
   ```

Editable mode makes the `dkoi` command read the source in the dkoi folder, so a change to the code takes effect without a new install. Run the commands in this guide with `.venv/bin/dkoi` or activate the environment first.

## Run with Docker {#docker}

The Dockerfile in the dkoi folder builds an image with Python 3.14. The image starts `dkoi serve schemas`, so it serves the device schemas in its `/app/schemas` folder.

1. Build the image from the dkoi folder:

   ```command id=inst-build norun="needs a Docker daemon; this build has none" env="Bash 5.2; Docker 29"
   docker build -t dkoi .
   ```

2. Run the image and mount the `schemas` folder read-only. The simulator listens on port 8000:

   ```command id=inst-run norun="needs a Docker daemon; this build has none" env="Bash 5.2; Docker 29"
   docker run -p 8000:8000 \
       -v "$(pwd)/schemas:/app/schemas:ro" dkoi
   ```

::: note
Do not add `dkoi serve schemas` after the image name. The image already runs that command, and the extra words stop the container with an unexpected argument error. Pass only the options that follow `serve`, such as `--mqtt-host mosquitto`.
:::

The Compose file in the dkoi folder starts two services. The `dkoi` service serves the HTTP API on port 8000 with five copies of each device schema and publishes JSON telemetry to the `mosquitto` service. It also serves Modbus TCP on port 5020 and OPC UA on port 4840. The `mosquitto` service is an MQTT broker on port 1883.

3. Start both services in the background:

   ```command id=inst-compose norun="needs a Docker daemon; this build has none" env="Bash 5.2; Docker Compose v2"
   docker compose up -d
   ```

4. Stop both services when you finish:

   ```command id=inst-down norun="needs a Docker daemon; this build has none" env="Bash 5.2; Docker Compose v2"
   docker compose down
   ```

## Set up shell completion {#completion}

The `completion` command prints a script for bash, zsh or fish. The script calls the `dkoi` binary that printed it, so generate it from the environment where you installed dkoi.

1. Save the bash script to a file:

   ```command id=inst-completion norun="writes into the user completion folder" env="Bash 5.2; dkoi 1.0.0"
   uv run dkoi completion bash > dkoi.bash
   ```

2. Move the file into the bash completion folder, such as `~/.local/share/bash-completion/completions/`.
3. Open a new shell so that it loads the script.

For zsh, run `uv run dkoi completion zsh` and save the output as a file named `_dkoi` in a folder listed in `fpath`. For fish, save the output of `uv run dkoi completion fish` as `~/.config/fish/completions/dkoi.fish`.

## Verify the installation {#verify}

1. Print the installed version:

   ```command id=inst-verify-version run="uv run --quiet dkoi version" env="Bash 5.2; dkoi 1.0.0"
   uv run dkoi version
   ```

2. Validate the example device schemas in the dkoi folder:

   ```command id=inst-verify-validate run="uv run --quiet dkoi validate ../schemas" env="Bash 5.2; dkoi 1.0.0"
   uv run dkoi validate ../schemas
   ```

The version command prints the version number:

```output for=inst-verify-version
1.6.0
```

The validation prints one line for the six example schemas:

```output for=inst-verify-validate
OK validated 6 device schema(s) (standard, profile=none)
```

If the shell reports `dkoi: command not found`, run the commands as `uv run dkoi` from the dkoi folder, or activate the virtual environment that holds the install.
