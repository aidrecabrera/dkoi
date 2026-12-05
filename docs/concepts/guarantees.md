---
title: What dkoi guarantees
doc_number: DK1A-04-THEORY-(6)
handbook: DKOI SIMULATOR HANDBOOK
part: THEORY OF OPERATION
section: "4"
subsection: "4.6"
subsystem: GUARANTEES
prefix: DKC
doc_type: theory-of-operation
profile: software
mode: standard
basic_date: 2026-11-02
change_date: 2026-11-02
applies_to: dkoi 1.6.0
allow_terms:
  - term: dkoi
    reason: product name
related:
  - title: How the tick engine runs
    type: theory of operation
    number: DK1A-04-THEORY-(2)
    file: runtime-model.md
  - title: How dkoi is tested
    type: explanation
    number: DK1A-04-THEORY-(5)
    file: testing-strategy.md
---

## Overview {#overview}

This page lists what dkoi guarantees, in which mode, and where it stops. A named test in the dkoi test suite checks each row, and the suite fails when that test or the row's sentence changes.

## Determinism {#determinism}

Each tick does its work in a fixed order, from the seeded random state to the snapshot, as [](#fig-tick) shows. [](#tab-determinism) lists what repeats because of that order.

::: figure {#fig-tick src=../concepts/figures/tick-loop.svg kind=flowchart}
Order of work in one engine tick, from the seeded random state to the snapshot
:::

::: table {#tab-determinism kind=data}
What repeats from run to run
| Parameter | Value |
|---|---|
| `dkoi step` and `dkoi test` with a seed | The same files and seed give the same values, `ts` and `seq` on every run, as one JSON line per published sample. |
| Each field's random stream | A field's values depend on the seed, the device id and the field name only: adding, reordering or renaming other fields leaves them unchanged. |
| Simulated time | Time counts whole ticks, so it does not drift: a million ticks of 0.1 s end at exactly 100,000 s. |
| `serve` under the manual clock | Nothing ticks until `POST /clock/advance`, so a client sees the same sequence as `step`. |
| `serve` under the realtime clock | Ticks follow absolute wall-clock deadlines, `runtime.speed` times faster. Values repeat with a seed, but what a client reads between ticks depends on when it reads. |
| Saved state | A run loaded from a saved state ends with the same outputs as the run that saved it. |
:::

## One sample, every transport {#transports}

[](#tab-transports) lists what the transports share for one tick.

::: table {#tab-transports kind=data}
What the transports share
| Parameter | Value |
|---|---|
| Payloads | Every transport carries the same values, `ts` and `seq` for a tick. The payloads match the AsyncAPI and OpenAPI contracts. The transports are REST, MQTT, Kafka, WebSocket and the file output. |
| Live check | `dkoi test-adapters --live` reads every Modbus register, OPC UA node and MQTT message with an independent client and compares it with REST. |
| Slow consumers | A transport that falls behind loses its oldest ticks, and counts them in `/health` and `/metrics`; it never slows the engine. |
:::

## Protocol support {#protocols}

[](#tab-protocols) lists the protocol features that the tests check.

::: table {#tab-protocols kind=data}
Protocol features
| Parameter | Value |
|---|---|
| Modbus TCP function codes | Codes 1 to 4 read. Codes 5, 6, 15 and 16 write. Exceptions 1, 2, 3, 10 and 11. |
| Modbus encodings | Integers from int16 to uint64, float32 and float64, strings and bitfields. Each reads back in pymodbus in the word orders ABCD, CDAB, BADC and DCBA. |
| Modbus addresses | `dkoi.lock.yaml` pins them, so a new field moves no address. |
| OPC UA | NoSecurity, or Basic256Sha256 with a user name and password; AnalogItemType, TwoStateDiscreteType and MultiStateDiscreteType; source timestamps from the simulated time; BadOutOfRange and BadTypeMismatch on refused writes. |
| MQTT | Versions 3.1.1 and 5 with TLS. Write results and report by exception. A retained status with a last will. |
| Sparkplug B 3.0 | Births and DDATA by exception. NDEATH as the last will, and DDEATH. NCMD rebirth, DCMD writes and the primary host STATE. Nobody has run the Eclipse TCK against dkoi. |
:::

## Limits {#limits}

- dkoi simulates devices for development and test networks; it is not a safety system, and its timing under the realtime clock depends on the host.
- `make bench` writes `build/bench.json` with the load time of 6,000 devices, ticks per second, Modbus reads per second and the machine it ran on. Each release attaches it. 6,000 devices load in under 2 s on a 4-CPU runner; the figures hold for the machine that measured them.
- Formulas and blocks model signals, not physics. Two signals correlate only where the schema writes the relation.
- A Modbus request that spans two devices answers for both or fails as a whole.
