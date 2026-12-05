---
title: How the tick engine runs
doc_number: DK1A-04-THEORY-(2)
handbook: DKOI SIMULATOR HANDBOOK
part: THEORY OF OPERATION
section: "4"
subsection: "4.2"
subsystem: TICK ENGINE
prefix: DKC
doc_type: theory-of-operation
profile: software
mode: standard
basic_date: 2026-11-01
change_date: 2026-11-01
applies_to: dkoi 1.0.0
allow_terms:
  - term: dkoi
    reason: product name
related:
  - title: dkoi architecture
    type: architecture
    number: DK1A-04-ARCH-(1)
    file: architecture.md
  - title: Run a deterministic simulation
    type: how-to guide
    number: DK1A-02-PROC-(5)
    file: ../how-to/run-deterministic-simulation.md
  - title: Telemetry generator reference
    type: reference
    number: DK1A-03-REF-(5)
    file: ../reference/telemetry-generators.md
  - title: How scenarios change a running simulation
    type: theory of operation
    number: DK1A-04-THEORY-(4)
    file: scenarios.md
---

## Overview {#overview}

The tick engine holds the devices of a run and advances them in fixed steps of simulated time. Each step moves every device forward, applies the scenario that is active, and checks the scenario assertions. A seed makes the sequence of values repeatable. The engine does not wait for a clock in the `step` command, and the `serve` command runs the same steps on a timer.

## Start-up {#startup}

Loading a target builds the engine state before the first tick:

- A project file sets the runtime, the profile, the device folder and the scenario folder. A folder without a project file loads its device files directly.
- Each device file becomes one device. The loader copies a device whose `scale` is above 1, and it gives each copy the suffix `_0001`, `_0002` and so on.
- Each telemetry field of a device gets a generator built from its settings. A formula field waits until the other fields have a value.
- A seed set in the project file, or given on the command line, starts the seeded random stream. A scenario that names a seed starts its own stream when the scenario activates.

## One tick {#tick}

On each tick, the engine does the following, in this order:

- The engine loads its own random state when the run has a seed.
- For each device, the engine skips the device when a dropout holds it. Otherwise the engine advances each generator, evaluates each formula, and evaluates each alarm.
- The engine adds the step to the elapsed time of the run.
- The engine applies the scenario steps whose time has come, and then the ramps and spikes in progress.
- The engine evaluates the assertions whose time has come.
- The engine saves its random state when the run has a seed, and it returns a snapshot of every device.

[](#fig-tick) shows the same order as a flowchart. A step with nothing to do passes without effect.

::: figure {#fig-tick src=../concepts/figures/tick-loop.svg kind=flowchart}
Order of work in one engine tick, from the seeded random state to the snapshot
:::

## Determinism {#determinism}

Since 1.2, each telemetry field has its own random stream. Its seed is a hash of the run seed, the device id and the field name, so the values of a field depend on nothing else. A new field, a new key order or a renamed file leaves the other fields as they were.

The setting `runtime.rng: legacy` restores the 1.0 model for the rest of 1.x, in which all fields draw in turn from one stream that the engine keeps. In that model, each tick loads the stream and lets the generators draw from it. The engine then saves the stream and restores the caller's global random stream. [](#fig-seed) shows that exchange. A plugin generator draws from its `rng` attribute when it uses one, and from the shared stream otherwise.

::: figure {#fig-seed src=../concepts/figures/deterministic-run.svg kind=sequence}
Exchange of random states between the caller and the engine during one seeded tick
:::

Two runs with the same seed, the same schemas and the same number of ticks produce the same values. A run without a seed draws from the global random stream of the process, so its values differ from run to run.

### Timestamps {#timestamps}

The `ts` field of a payload is the time of tick 0 plus the simulated time. Under `step` and the manual clock, tick 0 is a fixed date, so `ts` also repeats. Under the realtime clock, tick 0 is the start of the run, unless `runtime.epoch` sets it. Under `serve`, each transport reads the state on its own timer, so the messages of two served runs need not line up.

## Step and clock {#clock}

The step of the simulation is the runtime tick interval when a project file sets one. The project default is one second. Without a project file, the step is the shortest interval of the devices. The `step` command runs the given number of ticks as fast as the process can, and then it exits. The `serve` command runs the same tick on a timer of one step.

Since 1.2 the `serve` command follows `runtime.clock`. The realtime clock waits for an absolute deadline before each tick. The deadline is the start time plus the tick number times the tick, divided by `runtime.speed`, so a slow tick does not delay the later ones. The manual clock does not tick until a client calls `POST /clock/advance` with a count of ticks or a duration. `POST /clock/pause` and `POST /clock/resume` stop and restart the realtime clock, and `GET /clock` reports the tick, the simulated time and the mode.

## Replication {#replication}

A device file with a scale above 1 produces that many devices. The copies share the schema of the original, and each copy has its own id, its own generators and its own state. The copies draw from the same random stream, so the values of one copy depend on the number of copies that tick before it.

## Limits {#limits}

- The engine keeps no state between runs. Each run starts from the first tick.
- The loader reads the schemas once. A change to a schema file takes effect at the next load.
- The engine does not run user code. The behavior of a device comes from its generators, controls, alarms and scenarios.
