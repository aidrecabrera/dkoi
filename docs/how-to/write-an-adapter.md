---
title: Write a transport adapter
doc_number: DK1A-02-PROC-(12)
handbook: DKOI SIMULATOR HANDBOOK
part: PROCEDURES
section: "2"
subsection: "2.12"
subsystem: TRANSPORT ADAPTERS
prefix: DKH
doc_type: configuration
reader_role: developer
profile: software
mode: standard
basic_date: 2026-11-01
change_date: 2026-11-01
applies_to: dkoi 1.0.0
allow_terms:
  - term: dkoi
    reason: product name
reader_files:
  - name: dkoi_csv/__init__.py
    reason: the developer creates the adapter and the plugin in this module
  - name: run.py
    reason: the developer creates the launcher that runs the adapter
  - name: test_csv.py
    reason: the developer creates the test of the adapter
related:
  - title: Transport adapter reference
    type: reference
    number: DK1A-03-REF-(8)
    file: ../reference/adapters.md
  - title: Plugin API reference
    type: reference
    number: DK1A-03-REF-(14)
    file: ../reference/plugin-api.md
  - title: Check that the adapter contracts agree
    type: how-to guide
    number: DK1A-02-PROC-(11)
    file: test-adapters.md
---

## Before you start {#before}

A transport adapter sends the telemetry of a running simulation to another place, such as a file. This guide builds an adapter that writes CSV rows, and it runs the adapter beside a simulation. Since 1.5, `dkoi serve` starts an installed transport plugin from its project section, as [](#serve) shows; the launcher of this guide runs the adapter without installing it.

You need the following:

- dkoi 1.0.0, installed with uv or pip, in the environment that runs your adapter.
- Python 3.12 or later.
- pytest, to run the test of [](#test).

The sample package is in the folder `samples/write-an-adapter`. It holds the adapter, a launcher, a test and a device folder with one pump.

## Implement the adapter {#implement}

A transport adapter is a class with four members. [](#tab-members) lists them. The class needs no base class, because `TransportAdapter` is a protocol, and any class with these members matches it.

::: table {#tab-members kind=data}
Adapter members
| Parameter | Value |
|---|---|
| `name` | Class attribute with the adapter name. The sample uses `csv`. |
| `start()` | Async method that runs the adapter loop. dkoi starts it in its own task. |
| `stop()` | Async method that releases resources. dkoi calls it after cancelling the tasks. |
| `docs()` | Method that returns `TransportDocs` with the name, the transport and the details. |
:::

The sample adapter receives the engine in its constructor and reads the devices from it. [](#tab-attrs) lists the attributes that an adapter reads.

::: table {#tab-attrs kind=data}
Engine and device attributes
| Parameter | Value |
|---|---|
| `engine.devices` | Dictionary of the loaded devices, by device ID |
| `engine.step_interval()` | Seconds between two ticks: the tick interval if there is one, otherwise the shortest device interval, or 0.5 when the engine has no devices |
| `engine.get_device(id)` | The device with that ID, or `None` |
| `device.id` | The device ID, such as `pump_01` |
| `device.state` | Dictionary of the current value of each telemetry field |
| `device.last_tick_time` | Unix timestamp of the last tick |
| `device.metadata` | Metadata of the device, with each `faker:` value replaced by a generated value |
:::

The module `dkoi_csv/__init__.py` holds the adapter and the plugin. The adapter writes one row for each telemetry field of each device, on each step:

```python src=samples/write-an-adapter/dkoi_csv/__init__.py norun="a module of the sample package; the launcher and the test import it" env="Python 3.13; dkoi 1.0.0"
```

`start()` writes the rows, sleeps for `engine.step_interval()` seconds, and repeats. `write_once()` does the writing, so the test can call it without an event loop. `stop()` returns at once, because the adapter keeps no file open between writes.

## Run the adapter beside the simulation {#run}

`dkoi serve` runs the tick loop when the server starts, and it starts the built-in adapters and, since 1.5, the transport plugins of the project. A launcher of your own uses the same two parts. One is an `AdapterManager` for the adapters. The other is `run_tick_loop` from `shell.tick_task`, which drives the simulation.

The launcher `run.py` takes the device folder, the output file and the run time in seconds. It builds the engine, sets the seed to 42, and starts the adapter and the tick loop. After the run time, it cancels the tick loop and stops the adapter:

```python src=samples/write-an-adapter/run.py norun="a launcher; the command of this section runs it" env="Python 3.13; dkoi 1.0.0"
```

From the sample folder, run the launcher with a run time of 2.5 seconds, then count the rows of each field:

```command id=wa-run run="bash samples/write-an-adapter/run.sh" env="Bash 5.2; dkoi 1.0.0"
python run.py devices telemetry.csv 2.5
cut -d, -f2,3 telemetry.csv | sort | uniq -c
```

Each field has three rows. The adapter writes at 0 s, 1 s and 2 s, and the run stops at 2.5 s. The output is the following:

```output for=wa-run
      3 pump_01,motor_load
      3 pump_01,pressure
      3 pump_01,running
      3 pump_01,vibration
```

The `devices` folder holds one pump, `pump_01`. Its telemetry fields are `pressure`, `vibration`, `running` and `motor_load`. The adapter appends rows, so delete `telemetry.csv` before each run.

## Test the adapter {#test}

The test in `test_csv.py` builds an engine from the sample devices, calls `write_once()`, and checks the field names of the rows:

```python src=samples/write-an-adapter/test_csv.py norun="a test module; the command of this section runs it" env="Python 3.13; pytest 9.0.3"
```

From the sample folder, run the test. The filter prints the number of passed tests:

```command id=wa-test run="bash samples/write-an-adapter/test.sh" env="Bash 5.2; pytest 9.0.3"
pytest -q test_csv.py | grep -o '[0-9]* passed'
```

The output is the following:

```output for=wa-test
1 passed
```

The `dkoi test-adapters` command does not run this test. It checks the generated contracts of the built-in surfaces. The related page "Check that the adapter contracts agree" describes its checks.

## Register the adapter as a plugin {#plugin}

The `dkoi plugins` command lists the adapter after you install the package. The module also holds `CsvPlugin`, which registers the adapter under the name `csv`. The package declares the plugin class in the entry point group `dkoi.plugins`:

```toml src=samples/write-an-adapter/pyproject.toml norun="package metadata; the install step of this section reads it" env="hatchling"
```

dkoi creates an instance of `CsvPlugin` with no arguments, then calls its `register()` method. The package does not declare dkoi as a dependency, so install dkoi first, as [](#before) describes.

To install the package and list the plugins:

1. Install the sample package from the sample folder.

   ```command norun="installs a package into the environment; run it once in the sample folder" env="Bash 5.2; pip"
   pip install .
   ```

2. List the plugins with the loader.

   ```command norun="needs the package of step 1; prints a table with box-drawing characters" env="Bash 5.2; dkoi 1.0.0"
   dkoi plugins
   ```

3. Check that the table has a row with `transport` in Kind and `csv` in Name.

The new row shows that dkoi found the entry point. Registration alone does not start the adapter; a project section does, as the next section shows.

## Run the adapter from dkoi serve {#serve}

Since 1.5, a project section named after an installed transport starts it. dkoi passes the keys of the section, other than `enabled`, to `CsvAdapter` as keyword arguments. The `path` key arrives as text, and the adapter turns it into a `Path`. The sample project `samples/write-an-adapter/project` holds this project file, with the `csv` section at the end:

```yaml src=samples/write-an-adapter/project/dkoi.yaml norun="a project file; the test starts dkoi serve with it" env="dkoi 1.5.0"
```

Run `dkoi serve samples/write-an-adapter/project` from the project folder, and the rows appear in `telemetry.csv`. A section whose name no installed transport plugin registers stops `serve` with the message `transports.NAME names no installed transport plugin`.

## Verify the configuration {#verify}

To verify the adapter and the plugin, run these checks:

1. Run the test of [](#test). Check that the output is `1 passed`.
2. Delete `telemetry.csv`, then run the launcher of [](#run). Check that each field has three rows.
3. Run `dkoi plugins` again, as in [](#plugin). Check that the table has a `transport` row named `csv`.

## Error messages {#errors}

[](#tab-errors) lists the messages and symptoms of the adapter and the plugin, with their fixes.

::: table {#tab-errors kind=errors}
Adapter and plugin errors
| Message | Cause | Effect | Fix |
|---|---|---|---|
| `skipped plugin 'csv': TypeError: Entry point 'csv' does not provide a dkoi plugin` | The entry point loads to a function, or to an object with no `register()` method | Since 1.5 every dkoi command prints this warning and goes on without the plugin | Point the entry point at a class with no required arguments and a `register()` method, such as `CsvPlugin` |
| `skipped plugin 'csv': TypeError: CsvAdapter.__init__() missing 2 required positional arguments: 'engine' and 'path'` | The entry point names the adapter class, which needs arguments | Since 1.5 every dkoi command prints this warning and goes on without the plugin | Point the entry point at the plugin class, such as `CsvPlugin` |
| `invalid plugin name 'my adapter'` | The name given to the registry has a space, or it starts with a digit | Every dkoi command stops with this ValueError | Give the plugin a name that starts with a letter and holds only letters, digits, `_`, `.` and `-` |
| The `transport` row shows `(none)` | The environment that runs dkoi lacks the sample package | The table has no `csv` row | Install the sample package in the environment that runs dkoi |
| No error appears, and the file stops growing | An exception ends the `start()` task, and `AdapterManager` neither logs nor raises it | The other adapters and the tick loop keep running | Catch the exception in the `start()` loop, log it, and continue the loop |
| The row count grows on each run | The adapter appends to the file, so the rows of earlier runs stay | The counts include the earlier runs | Delete the file before each run |
:::
