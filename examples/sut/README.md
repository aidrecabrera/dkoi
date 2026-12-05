# A reference system under test

`sut.py` stands in for the software that dkoi tests. It polls the pump's pressure over REST. Above 8 bar it posts an alert to dkoi's sink and writes a safe setpoint of 5 bar to the pump's holding register over Modbus.

The scenario in `scenarios/overpressure.yaml` raises the pressure target to 8.6 bar and checks three things: an alert arrives within 5 s of the alarm, the setpoint write arrives within 10 s, and the pressure falls below 6 bar.

```bash
dkoi test examples/sut --sut "python sut.py" --junit build/sut.xml
```

Set `SUT_THRESHOLD=9` to see the scenario fail: the pressure never passes 9 bar, so no alert arrives.
