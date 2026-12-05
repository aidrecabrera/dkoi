---
title: How scenarios change a running simulation
doc_number: DK1A-04-THEORY-(4)
handbook: DKOI SIMULATOR HANDBOOK
part: THEORY OF OPERATION
section: "4"
subsection: "4.4"
subsystem: SCENARIOS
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
  - title: Scenario schema reference
    type: reference
    number: DK1A-03-REF-(4)
    file: ../reference/scenario-schema.md
  - title: Write a scenario
    type: how-to guide
    number: DK1A-02-PROC-(4)
    file: ../how-to/write-a-scenario.md
  - title: How the tick engine runs
    type: theory of operation
    number: DK1A-04-THEORY-(2)
    file: runtime-model.md
  - title: Control reference
    type: reference
    number: DK1A-03-REF-(6)
    file: ../reference/controls.md
---

## Overview {#overview}

A scenario is a timed script that runs against a live simulation. It changes the telemetry of devices at set times, and it checks the telemetry at set times. The device schemas describe a device in steady state. A scenario describes what happens to the devices over time, such as a pump that ramps up, a sensor that stops reporting, or a fault that clears.

## Activation {#activation}

A scenario runs only when it is active. The project file can name a default scenario, which becomes active when the project loads. The `step` command activates a scenario with `--scenario`. The REST API activates one with `POST /scenarios/{name}/start`. A scenario that is not active does nothing, and a run can have only one active scenario. When a scenario activates, its seed, if it has one, starts the random stream of the run.

## Timeline {#timeline}

The timeline holds steps. The engine applies each step once, on the first tick at or after its time. Four kinds of action are available.

A `set` writes a value once. A `ramp` moves a value in a straight line over a set time. A `spike` writes a value for a set time and then writes back the value that it replaced. A `dropout` stops a device for a set time, so its values hold still and the device skips its ticks.

Each action writes to a target, which names a device, a field and optionally an attribute. An action changes the target only when the generator of the field accepts the write. A `target_walk` field accepts the `target` attribute and nothing else. A `random_walk` field ignores every write. A `set`, `ramp` or `spike` on a field that ignores the write therefore has no effect, and the run reports no error.

## Assertions {#assertions}

An assertion runs at its time and compares each named target with an expected value. The comparison is exact, so a value that differs in the last digit fails. The engine keeps the results for the run, and the scenario status endpoint returns them. The `step` command prints each result, and it exits with code 1 when an assertion fails or when the run ends before the time of an assertion.

[](#fig-timeline) shows an example timeline with each kind of action and one assertion.

::: figure {#fig-timeline src=../concepts/figures/scenario-timeline.svg kind=timeline}
Example scenario timeline with a set, a ramp, a spike, a dropout and an assertion
:::

## Interaction with controls {#controls}

Scenario writes skip the checks that protect a control, such as its limits and its allowed values. A scenario can therefore set a value that a control would refuse. A scenario and a control that write the same field do not coordinate. The later write of the tick wins.

## Limits {#limits}

- A scenario cannot add a device or a field. It can only change fields that the schemas declare.
- The engine does not check a scenario field name at load. A name that the device does not have fails at the step that uses it.
- Only one scenario is active at a time. Activating another scenario replaces the first.
