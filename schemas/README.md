# Example device schemas

This folder holds six device schemas that dkoi 1.0.0 runs as they are. Point any dkoi command at the folder to load all six:

```bash
uv run dkoi serve schemas
```

Each file defines one device with a 1 s update interval:

| File | Device ID | Telemetry fields | Controls |
| --- | --- | --- | --- |
| `example_pump.yaml` | `industrial_pump_01` | `discharge_pressure`<br>`flow`<br>`motor_current`<br>`bearing_vibration_rms`<br>`status` | `flow_setpoint`<br>`pressure_setpoint` |
| `example_hvac.yaml` | `rooftop_hvac_01` | `zone_temperature`<br>`supply_air_humidity`<br>`supply_fan_vibration`<br>`operating_mode` | `zone_setpoint`<br>`fan_enable`<br>`mode_override` |
| `example_fleet_vehicle.yaml` | `fleet_vehicle_01` | `battery_soc`<br>`tire_pressure_psi`<br>`motor_temperature_c`<br>`ignition_state`<br>`vehicle_class` | `charge_target`<br>`ignition_mode` |
| `example_manufacturing_line.yaml` | `manufacturing_line_01` | `line_speed_mpm`<br>`spindle_vibration`<br>`coolant_temperature_c`<br>`machine_state`<br>`recipe_name` | `line_speed_setpoint`<br>`machine_mode`<br>`spindle_enable` |
| `example_solar_inverter.yaml` | `solar_inverter_01` | `dc_power_kw`<br>`panel_temperature_c`<br>`grid_frequency_hz`<br>`operating_state` | `output_limit_kw`<br>`inverter_enable`<br>`curtailment_mode` |
| `example_warehouse_environment.yaml` | `warehouse_env_01` | `aisle_temperature_c`<br>`relative_humidity_pct`<br>`pm25_ugm3`<br>`ventilation_vibration`<br>`ventilation_state` | `temperature_setpoint`<br>`fan_enable`<br>`ventilation_mode` |

None of the six defines an alarm.

## Start a new device from an example

To make a device of your own:

1. Copy the example closest to your equipment into your project's device folder.
2. Change the `id` value to a new device ID. Each ID must be unique in a project.
3. Rename, add or remove fields under `telemetry`, and choose a generator for each field. A `target_walk` suits a value that follows a setpoint, a `random_walk` a noisy sensor, a `sine_wave` a cyclic signal, a `state_machine` an operating mode and a `constant` a fixed reading.
4. Point each control's `targets` at a field and attribute that exist, such as `flow.target`. `dkoi validate` warns about an attribute that the generator cannot write.
5. Check the file:

   ```bash
   uv run dkoi validate path/to/devices
   ```

Each example starts with `schema: dkoi.device/v1` and identifies the device with `id`. dkoi 1.0.0 also accepts the older `device` key in place of `id`. When a file sets both keys, the two values must match.

The [device schema reference](../docs/reference/device-schema.md) lists every field, and the [generator reference](../docs/reference/telemetry-generators.md) lists every generator parameter.
