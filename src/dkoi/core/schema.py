from datetime import UTC, datetime
import math
from pathlib import Path
from typing import Annotated, Any, Literal, Self

from pydantic import BaseModel, ConfigDict, Field, PrivateAttr, WithJsonSchema, field_validator, model_validator

# a duration is seconds, or text such as 500ms, 1s, 2m or 1h; the JSON Schema says so for editors
_DURATION_SCHEMA = {
    "anyOf": [
        {"type": "number"},
        {"type": "string", "pattern": "^\\s*[0-9]*\\.?[0-9]+\\s*(ms|s|m|h)?\\s*$"},
    ]
}
_EPOCH_SCHEMA = {
    "anyOf": [{"type": "number"}, {"type": "string", "format": "date-time"}, {"type": "null"}],
}
Duration = Annotated[float, WithJsonSchema(_DURATION_SCHEMA)]


def since(version: str, default: Any, alias: str | None = None) -> Any:
    """A field added in a 1.x release. `dkoi validate` reports the newest release that the files use."""
    return Field(default=default, alias=alias, json_schema_extra={"since": version})


def parse_duration_seconds(value: Any) -> float:
    if isinstance(value, bool):
        raise TypeError("duration cannot be a boolean")
    if isinstance(value, int | float):
        return float(value)
    if not isinstance(value, str):
        raise TypeError("duration must be a number of seconds or a string such as '500ms', '1s', '2m', or '1h'")

    text = value.strip().lower()
    for suffix, multiplier in (("ms", 0.001), ("s", 1.0), ("m", 60.0), ("h", 3600.0)):
        if text.endswith(suffix):
            return float(text[: -len(suffix)].strip()) * multiplier
    return float(text)


def _positive_duration(value: float) -> float:
    if value <= 0:
        raise ValueError("duration must be greater than 0")
    return value


class ModbusBindingConfig(BaseModel):
    """Where and how the Modbus server serves one field. Every key is optional."""

    model_config = ConfigDict(extra="forbid")

    unit: int | None = Field(default=None, ge=1, le=247)
    table: (
        Literal["input", "holding", "discrete", "coil", "input_register", "holding_register", "discrete_input"] | None
    ) = None
    address: int | None = Field(default=None, ge=0, le=65535)
    type: (
        Literal["int16", "uint16", "int32", "uint32", "int64", "uint64", "float32", "float64", "string", "bitfield"]
        | None
    ) = None
    word_order: Literal["ABCD", "CDAB", "BADC", "DCBA"] = "ABCD"
    scale: float = 1.0
    offset: float = 0.0
    length: int | None = Field(default=None, ge=1, le=123)
    missing: Literal["zero", "hold", "nan", "sentinel"] = "zero"
    sentinel: float | None = None
    enum: dict[str, int] | None = None
    overflow: Literal["clamp", "wrap"] = "clamp"

    @model_validator(mode="after")
    def check_encoding(self) -> Self:
        if self.scale == 0 or not math.isfinite(self.scale):
            raise ValueError("scale must be a finite number other than 0")
        if self.type == "string" and self.length is None:
            raise ValueError("a string needs length, the number of registers")
        if self.length is not None and self.type != "string":
            raise ValueError("length applies only to type string")
        if self.missing == "sentinel" and self.sentinel is None:
            raise ValueError("missing: sentinel needs a sentinel value, such as 32768")
        if self.enum is not None and self.type not in ("int16", "uint16", "int32", "uint32"):
            raise ValueError("enum needs an integer type, such as uint16")
        return self


class OpcUaBindingConfig(BaseModel):
    """The OPC UA type of a field's variable. Without it, the default data type mapping applies."""

    model_config = ConfigDict(extra="forbid")

    type: Literal["AnalogItemType", "TwoStateDiscreteType", "MultiStateDiscreteType"] | None = None
    data_type: (
        Literal["Double", "Float", "Int16", "Int32", "Int64", "UInt16", "UInt32", "UInt64", "Boolean", "String"] | None
    ) = None
    eu_range: list[float] | None = None
    true_state: str = "true"
    false_state: str = "false"
    states: list[str] | None = None

    @model_validator(mode="after")
    def check_range(self) -> Self:
        if self.eu_range is not None and (len(self.eu_range) != 2 or self.eu_range[0] > self.eu_range[1]):
            raise ValueError("eu_range is [low, high] with low at most high")
        return self


class BindingsConfig(BaseModel):
    model_config = ConfigDict(extra="forbid")

    modbus: ModbusBindingConfig | None = None
    opcua: OpcUaBindingConfig | None = since("1.5", None)


class GeneratorConfig(BaseModel):
    model_config = ConfigDict(extra="allow")

    type: str
    generator: str
    initial: Any | None = None
    unit: str | None = None
    on_missing: Literal["null", "hold", "omit"] = since("1.3", "null")
    bindings: BindingsConfig | None = since("1.3", None)
    vary: dict[str, float] | None = since("1.6", None)


class AlarmConfig(BaseModel):
    model_config = ConfigDict(extra="forbid")

    condition: str
    severity: str
    deadband: float | None = since("1.5", None)
    on_delay: Duration | None = since("1.5", None)
    off_delay: Duration | None = since("1.5", None)
    latch: bool = since("1.5", False)
    priority: int | None = since("1.5", None)

    @field_validator("on_delay", "off_delay", mode="before")
    @classmethod
    def parse_delay(cls, value: Any) -> float | None:
        return None if value is None else parse_duration_seconds(value)

    @model_validator(mode="after")
    def check_ranges(self) -> Self:
        if self.deadband is not None and self.deadband < 0:
            raise ValueError("deadband must be 0 or more")
        for name in ("on_delay", "off_delay"):
            value = getattr(self, name)
            if value is not None and value < 0:
                raise ValueError(f"{name} must be 0 or more")
        if self.priority is not None and not 1 <= self.priority <= 1000:
            raise ValueError("priority must be from 1 to 1000")
        return self


class ControlConfig(BaseModel):
    model_config = ConfigDict(populate_by_name=True, extra="allow")

    type: str
    targets: str | None = None
    target: str | None = None
    allowed: list[str] | None = None
    effects: dict[str, Any] | None = None
    event: str | None = None
    min: float | None = None
    max: float | None = None
    bindings: BindingsConfig | None = since("1.3", None)

    @model_validator(mode="after")
    def normalize_target(self) -> Self:
        if self.targets and self.target and self.targets != self.target:
            raise ValueError("targets and target must reference the same telemetry path")
        if self.targets is None and self.target is not None:
            self.targets = self.target
        return self


class DeviceConfig(BaseModel):
    model_config = ConfigDict(populate_by_name=True, extra="forbid")

    schema_: Literal["dkoi.device/v1"] | None = Field(default=None, alias="schema")
    id: str = ""
    device: str = ""
    kind: str | None = None
    site: str | None = None
    area: str | None = None
    line: str | None = None
    interval: Duration
    telemetry: dict[str, GeneratorConfig]
    controls: dict[str, ControlConfig] = Field(default_factory=dict)
    alarms: dict[str, AlarmConfig] = Field(default_factory=dict)
    metadata: dict[str, Any] = Field(default_factory=dict)
    tags: list[str] = Field(default_factory=list)
    relationships: dict[str, Any] = Field(default_factory=dict)
    _sets_device: bool = PrivateAttr(default=False)

    @field_validator("interval", mode="before")
    @classmethod
    def parse_interval(cls, value: Any) -> float:
        return parse_duration_seconds(value)

    @field_validator("interval")
    @classmethod
    def validate_interval(cls, value: float) -> float:
        return _positive_duration(value)

    @model_validator(mode="after")
    def normalize_identity(self) -> Self:
        self._sets_device = "device" in self.model_fields_set  # before the copy below marks it as set
        if self.device and self.id and self.device != self.id:
            raise ValueError("device and id must match when both are provided")
        if not self.device and self.id:
            self.device = self.id
        if not self.id and self.device:
            self.id = self.device
        if not self.device:
            raise ValueError("device id is required; set 'id'")
        return self

    @property
    def sets_device_alias(self) -> bool:
        return self._sets_device


class RuntimeConfig(BaseModel):
    model_config = ConfigDict(extra="forbid")

    clock: Literal["realtime", "manual"] = "realtime"
    speed: float = since("1.2", 1.0)
    seed: int | None = None
    rng: Literal["streams", "legacy"] = since("1.2", "streams")
    epoch: Annotated[float | None, WithJsonSchema(_EPOCH_SCHEMA)] = since("1.2", None)
    publish: Literal["interval", "every_tick"] = since("1.2", "interval")
    fail_fast: bool = since("1.2", False)
    startup_timeout: float = since("1.2", 10.0)

    @field_validator("epoch", mode="before")
    @classmethod
    def parse_epoch(cls, value: Any) -> Any:
        if isinstance(value, datetime):
            return value.timestamp() if value.tzinfo else value.replace(tzinfo=UTC).timestamp()
        if isinstance(value, str):
            parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
            return parsed.timestamp() if parsed.tzinfo else parsed.replace(tzinfo=UTC).timestamp()
        return value

    tick: Duration = 1.0
    scale: int = 1

    @field_validator("tick", mode="before")
    @classmethod
    def parse_tick(cls, value: Any) -> float:
        return parse_duration_seconds(value)

    @field_validator("tick")
    @classmethod
    def validate_tick(cls, value: float) -> float:
        return _positive_duration(value)

    @field_validator("speed")
    @classmethod
    def validate_speed(cls, value: float) -> float:
        if value <= 0:
            raise ValueError("speed must be greater than 0")
        return value

    @field_validator("scale")
    @classmethod
    def validate_scale(cls, value: int) -> int:
        if value < 1:
            raise ValueError("scale must be at least 1")
        return value


class ProfileConfig(BaseModel):
    model_config = ConfigDict(extra="forbid")

    active: str = "personal"


class DevicePathConfig(BaseModel):
    model_config = ConfigDict(extra="forbid")

    path: Path = Path("./devices")


class ScenarioPathConfig(BaseModel):
    model_config = ConfigDict(extra="forbid")

    path: Path = Path("./scenarios")
    default: str | None = None


class ScenarioRampConfig(BaseModel):
    model_config = ConfigDict(extra="allow")

    over: Duration

    @field_validator("over", mode="before")
    @classmethod
    def parse_over(cls, value: Any) -> float:
        return parse_duration_seconds(value)

    @field_validator("over")
    @classmethod
    def validate_over(cls, value: float) -> float:
        return _positive_duration(value)

    @model_validator(mode="after")
    def validate_targets(self) -> Self:
        if not self.target_values():
            raise ValueError("ramp must define at least one target")
        return self

    def target_values(self) -> dict[str, Any]:
        return dict(self.model_extra or {})


class ScenarioSpikeConfig(BaseModel):
    model_config = ConfigDict(extra="forbid")

    value: Any
    duration: Duration

    @field_validator("duration", mode="before")
    @classmethod
    def parse_duration(cls, value: Any) -> float:
        return parse_duration_seconds(value)

    @field_validator("duration")
    @classmethod
    def validate_duration(cls, value: float) -> float:
        return _positive_duration(value)


class ScenarioDropoutConfig(BaseModel):
    model_config = ConfigDict(extra="forbid")

    device: str
    duration: Duration
    modbus: Literal["silent", "gateway_target_failed"] = since("1.2", "silent")

    @field_validator("duration", mode="before")
    @classmethod
    def parse_duration(cls, value: Any) -> float:
        return parse_duration_seconds(value)

    @field_validator("duration")
    @classmethod
    def validate_duration(cls, value: float) -> float:
        return _positive_duration(value)


FAULT_KINDS = (
    "stuck", "drift", "noise_burst", "quantize",
    "modbus_exception", "modbus_delay", "modbus_no_response", "opcua_status",
    "mqtt_disconnect", "duplicate", "out_of_order", "timestamp_skew",
)  # fmt: skip
SIGNAL_FAULTS = frozenset({"stuck", "drift", "noise_burst", "quantize"})


class ScenarioFaultConfig(BaseModel):
    """A fault on one device for a duration, from the tick after its step."""

    model_config = ConfigDict(extra="forbid")

    device: str
    kind: Literal[
        "stuck", "drift", "noise_burst", "quantize",
        "modbus_exception", "modbus_delay", "modbus_no_response", "opcua_status",
        "mqtt_disconnect", "duplicate", "out_of_order", "timestamp_skew",
    ]  # fmt: skip
    duration: Duration
    field: str | None = None
    rate: float = 0.0
    sigma: float = 1.0
    step: float = 1.0
    code: int | str | None = None
    delay: Duration = 0.0
    skew: float = 0.0
    probability: float = 1.0

    @field_validator("duration", "delay", mode="before")
    @classmethod
    def parse_times(cls, value: Any) -> float:
        return parse_duration_seconds(value)

    @model_validator(mode="after")
    def check(self) -> Self:
        if self.kind in SIGNAL_FAULTS and not self.field:
            raise ValueError(f"a {self.kind} fault needs field")
        if self.kind == "modbus_exception" and not (isinstance(self.code, int) and 1 <= self.code <= 255):
            raise ValueError("a modbus_exception fault needs code, from 1 to 255")
        if self.kind == "opcua_status" and not isinstance(self.code, str):
            raise ValueError("an opcua_status fault needs code, a status code name such as BadSensorFailure")
        if not 0 <= self.probability <= 1:
            raise ValueError("probability is from 0 to 1")
        if self.kind == "quantize" and self.step <= 0:
            raise ValueError("step must be greater than 0")
        return self


class ScenarioStepConfig(BaseModel):
    model_config = ConfigDict(populate_by_name=True, extra="forbid")

    at: Duration
    name: str | None = since("1.4", None)
    set_values: dict[str, Any] = Field(default_factory=dict, alias="set")
    ramp: ScenarioRampConfig | None = None
    spike: dict[str, ScenarioSpikeConfig] = Field(default_factory=dict)
    dropout: ScenarioDropoutConfig | None = None
    action: dict[str, Any] | None = since("1.5", None)
    fault: ScenarioFaultConfig | None = since("1.5", None)

    @field_validator("at", mode="before")
    @classmethod
    def parse_at(cls, value: Any) -> float:
        return parse_duration_seconds(value)

    @model_validator(mode="after")
    def validate_action(self) -> Self:
        if (
            not self.set_values
            and self.ramp is None
            and not self.spike
            and self.dropout is None
            and not self.action
            and self.fault is None
        ):
            raise ValueError("scenario timeline step must define set, ramp, spike, dropout, action, or fault")
        if self.action is not None and not isinstance(self.action.get("name"), str):
            raise ValueError("an action needs the name of a scenario action plugin")
        return self


class ObservedRegisterConfig(BaseModel):
    model_config = ConfigDict(extra="forbid")

    table: Literal["holding", "coil", "holding_register"] = "holding"
    address: int = Field(ge=0, le=65535)


class ObserveChannelConfig(BaseModel):
    """One source of what the system under test does. Set exactly one key."""

    model_config = ConfigDict(extra="forbid")

    mqtt: dict[Literal["subscribe"], str] | None = None
    http: dict[str, Any] | None = None
    modbus_writes: dict[Literal["device"], str] | None = None
    opcua_writes: dict[Literal["device"], str] | None = None

    @model_validator(mode="after")
    def one_source(self) -> Self:
        given = [key for key in ("mqtt", "http", "modbus_writes", "opcua_writes") if getattr(self, key) is not None]
        if len(given) != 1:
            raise ValueError("an observe channel sets exactly one of mqtt, http, modbus_writes or opcua_writes")
        if self.mqtt is not None and "subscribe" not in self.mqtt:
            raise ValueError("an mqtt channel needs subscribe, such as plant/alerts/#")
        return self

    @property
    def source(self) -> str:
        return next(key for key in ("mqtt", "http", "modbus_writes", "opcua_writes") if getattr(self, key) is not None)


class ScenarioAssertionConfig(BaseModel):
    """One check of the device state. at checks one tick; during checks every tick of a window and fails
    at the first tick that does not hold; within passes at the first tick that holds, counted from the
    step that after names. An expect value is a value to equal, or a map of operators."""

    model_config = ConfigDict(extra="forbid", populate_by_name=True)

    at: Duration | None = None
    during: list[Duration] | None = since("1.4", None)
    within: Duration | None = since("1.4", None)
    after: str | None = since("1.4", None)
    expect: dict[str, Any] = Field(default_factory=dict)
    message: str | None = since("1.4", None)
    match: dict[str, Any] = since("1.4", {})
    write: str | None = since("1.4", None)
    register_: ObservedRegisterConfig | None = since("1.4", None, alias="register")
    node: str | None = since("1.4", None)
    value: Any = since("1.4", None)
    count: int = since("1.4", 1)
    never: bool = since("1.4", False)
    _start: float = PrivateAttr(default=0.0)
    _end: float = PrivateAttr(default=0.0)

    @field_validator("at", "within", mode="before")
    @classmethod
    def parse_at(cls, value: Any) -> float | None:
        return None if value is None else parse_duration_seconds(value)

    @field_validator("during", mode="before")
    @classmethod
    def parse_during(cls, value: Any) -> list[float] | None:
        if value is None:
            return None
        if not isinstance(value, list | tuple) or len(value) != 2:
            raise ValueError("during takes two times, such as [10s, 20s]")
        start, end = (parse_duration_seconds(item) for item in value)
        if end < start:
            raise ValueError("during must end at or after its start")
        return [start, end]

    @model_validator(mode="after")
    def validate_window(self) -> Self:
        given = [key for key in ("at", "during", "within") if getattr(self, key) is not None]
        if len(given) != 1:
            raise ValueError("an assertion needs exactly one of at, during or within")
        if (self.within is None) != (self.after is None):
            raise ValueError("within and after go together: within 20s after a named step")
        kinds = [key for key in ("message", "write") if getattr(self, key) is not None] + (
            ["expect"] if self.expect else []
        )
        if len(kinds) > 1:
            raise ValueError("an assertion checks one of expect, message or write")
        if kinds and kinds[0] != "expect" and self.at is not None:
            raise ValueError(f"a {kinds[0]} assertion needs a window: during, or within and after")
        if self.write is not None and (self.register_ is None) == (self.node is None):
            raise ValueError("a write assertion names a register or a node")
        if self.count < 1:
            raise ValueError("count must be 1 or more")
        if self.at is not None:
            self._start = self._end = self.at
        elif self.during is not None:
            self._start, self._end = self.during
        return self

    @property
    def window(self) -> tuple[float, float]:
        """Seconds from scenario activation at which the check starts and ends."""
        return self._start, self._end

    @property
    def anchor_alarm(self) -> str | None:
        """DEVICE.ALARM when after is alarm:DEVICE.ALARM: the window starts when that alarm becomes active."""
        if self.after is not None and self.after.startswith("alarm:"):
            return self.after.removeprefix("alarm:")
        return None

    def resolve(self, steps: dict[str, float]) -> None:
        if self.after is not None and self.within is not None:
            if self.anchor_alarm is not None:
                self._start, self._end = math.inf, math.inf  # known only when the alarm fires
                return
            if self.after not in steps:
                raise ValueError(f"after names no step: '{self.after}'")
            self._start = steps[self.after]
            self._end = self._start + self.within


class ScenarioIncludeConfig(BaseModel):
    """Another scenario of the folder, copied in at an offset with its parameters set."""

    model_config = ConfigDict(extra="forbid", populate_by_name=True)

    scenario: str
    at: Duration = 0.0
    params: dict[str, Any] = Field(default_factory=dict)
    as_: str | None = Field(default=None, alias="as")

    @field_validator("at", mode="before")
    @classmethod
    def parse_at(cls, value: Any) -> float:
        return parse_duration_seconds(value)


class ScenarioConfig(BaseModel):
    model_config = ConfigDict(populate_by_name=True, extra="forbid")

    schema_: Literal["dkoi.scenario/v1"] = Field(alias="schema")
    name: str
    seed: int | None = None
    params: dict[str, Any] = since("1.6", {})
    include: list[str | ScenarioIncludeConfig] = since("1.6", [])
    observe: dict[str, ObserveChannelConfig] = since("1.4", {})
    timeline: list[ScenarioStepConfig] = Field(default_factory=list)
    assertions: list[ScenarioAssertionConfig] = Field(default_factory=list)

    @model_validator(mode="after")
    def sort_timeline(self) -> Self:
        for assertion in self.assertions:
            channel = assertion.message or assertion.write
            if channel is not None and channel not in self.observe:
                raise ValueError(f"no observe channel is named '{channel}'")
        self.timeline.sort(key=lambda step: step.at)
        steps: dict[str, float] = {}
        for step in self.timeline:
            if step.name is not None:
                if step.name in steps:
                    raise ValueError(f"two steps are named '{step.name}'")
                steps[step.name] = step.at
        for assertion in self.assertions:
            assertion.resolve(steps)
        self.assertions.sort(key=lambda assertion: assertion.window[1])
        return self


class RestTransportConfig(BaseModel):
    model_config = ConfigDict(extra="forbid")

    enabled: bool = True
    host: str = "0.0.0.0"
    port: int = 8000
    cors_origins: list[str] = since("1.6", [])


class WebSocketTransportConfig(BaseModel):
    model_config = ConfigDict(extra="forbid")

    enabled: bool = True


class MqttTransportConfig(BaseModel):
    model_config = ConfigDict(extra="forbid")

    enabled: bool = False
    url: str = "mqtt://localhost:1883"
    topic_prefix: str = "dkoi"
    telemetry_topic: str = "{prefix}/{device}/telemetry"
    qos: int = 0
    retain: bool = False
    format: str = "json"

    @field_validator("format")
    @classmethod
    def known_format(cls, value: str) -> str:
        from dkoi.serializers import known_formats

        if value not in known_formats():
            raise ValueError(f"unknown format '{value}'; use one of {', '.join(known_formats())}")
        return value

    ca_file: Path | None = since("1.1", None)
    cert_file: Path | None = since("1.1", None)
    key_file: Path | None = since("1.1", None)
    control_topic: str | None = since("1.5", None)
    status: bool = since("1.5", False)
    keepalive: int = since("1.5", 60)
    version: Literal["3.1.1", "5"] = since("1.5", "3.1.1")  # 5 answers the MQTT v5 response topic
    report: Literal["interval", "exception"] = since("1.5", "interval")
    deadband: float = since("1.5", 0.0)

    @field_validator("qos")
    @classmethod
    def validate_qos(cls, value: int) -> int:
        if value not in {0, 1, 2}:
            raise ValueError("MQTT QoS must be 0, 1, or 2")
        return value


class OpcUaTransportConfig(BaseModel):
    model_config = ConfigDict(extra="forbid")

    enabled: bool = False
    endpoint: str = "opc.tcp://0.0.0.0:4840"
    namespace: str = "urn:dkoi"
    security: list[Literal["none", "basic256sha256_sign", "basic256sha256_sign_encrypt"]] = since("1.6", ["none"])
    users: dict[str, str] = since("1.6", {})
    anonymous: bool = since("1.6", True)
    certificate_dir: Path = since("1.6", Path(".dkoi/opcua"))


class ModbusTransportConfig(BaseModel):
    model_config = ConfigDict(extra="forbid")

    enabled: bool = False
    host: str = "0.0.0.0"
    port: int = 5020
    units: Literal["shared", "per_device"] = since("1.3", "shared")
    partial_write: Literal["reject", "buffer"] = since("1.3", "reject")
    lock: bool = since("1.3", True)


class KafkaTransportConfig(BaseModel):
    model_config = ConfigDict(extra="forbid")

    enabled: bool = False
    bootstrap: str = "localhost:9092"
    topic_prefix: str = "dkoi"
    topic_strategy: Literal["per_device", "shared"] = since("1.6", "per_device")
    security_protocol: Literal["PLAINTEXT", "SSL", "SASL_PLAINTEXT", "SASL_SSL"] = since("1.6", "PLAINTEXT")
    sasl_mechanism: Literal["PLAIN", "SCRAM-SHA-256", "SCRAM-SHA-512"] | None = since("1.6", None)
    username_env: str = since("1.6", "DKOI_KAFKA_USERNAME")
    password_env: str = since("1.6", "DKOI_KAFKA_PASSWORD")
    ca_file: Path | None = since("1.6", None)
    format: str = "json"

    @field_validator("format")
    @classmethod
    def known_format(cls, value: str) -> str:
        from dkoi.serializers import known_formats

        if value not in known_formats():
            raise ValueError(f"unknown format '{value}'; use one of {', '.join(known_formats())}")
        return value


class InfluxTransportConfig(BaseModel):
    model_config = ConfigDict(extra="forbid")

    enabled: bool = False
    url: str = ""
    measurement: str = "dkoi_telemetry"

    @model_validator(mode="after")
    def validate_url(self) -> Self:
        if self.enabled and not self.url:
            raise ValueError("influx url is required when influx transport is enabled")
        if self.url and not self.url.startswith(("http://", "https://")):
            raise ValueError("influx url must use http:// or https://")
        return self


class FileTransportConfig(BaseModel):
    model_config = ConfigDict(extra="forbid")

    enabled: bool = False
    path: Path = Path("dkoi-telemetry.jsonl")
    format: Literal["jsonl"] = "jsonl"
    include_metadata: bool = False


class WebhookTransportConfig(BaseModel):
    model_config = ConfigDict(extra="forbid")

    enabled: bool = False
    url: str = ""
    timeout: Duration = 5.0
    include_metadata: bool = False
    headers: dict[str, str] = Field(default_factory=dict)

    @field_validator("timeout", mode="before")
    @classmethod
    def parse_timeout(cls, value: Any) -> float:
        return parse_duration_seconds(value)

    @field_validator("timeout")
    @classmethod
    def validate_timeout(cls, value: float) -> float:
        return _positive_duration(value)

    @model_validator(mode="after")
    def validate_url(self) -> Self:
        if self.enabled and not self.url:
            raise ValueError("webhook url is required when webhook transport is enabled")
        if self.url and not self.url.startswith(("http://", "https://")):
            raise ValueError("webhook url must use http:// or https://")
        return self


class SparkplugTransportConfig(BaseModel):
    """A Sparkplug B 3.0 edge node whose devices are dkoi's devices."""

    model_config = ConfigDict(extra="forbid")

    enabled: bool = False
    url: str = "mqtt://localhost:1883"
    group_id: str = "dkoi"
    edge_node_id: str = "dkoi"
    primary_host: str | None = None


class TransportsConfig(BaseModel):
    """The built-in transports, and one section per transport plugin, named as it registers."""

    model_config = ConfigDict(extra="allow")

    rest: RestTransportConfig = Field(default_factory=RestTransportConfig)
    websocket: WebSocketTransportConfig = Field(default_factory=WebSocketTransportConfig)
    mqtt: MqttTransportConfig = Field(default_factory=MqttTransportConfig)
    opcua: OpcUaTransportConfig = Field(default_factory=OpcUaTransportConfig)
    modbus: ModbusTransportConfig = Field(default_factory=ModbusTransportConfig)
    kafka: KafkaTransportConfig = Field(default_factory=KafkaTransportConfig)
    influx: InfluxTransportConfig = Field(default_factory=InfluxTransportConfig)
    file: FileTransportConfig = Field(default_factory=FileTransportConfig)
    webhook: WebhookTransportConfig = Field(default_factory=WebhookTransportConfig)
    sparkplug: SparkplugTransportConfig = since("1.5", SparkplugTransportConfig())

    @model_validator(mode="after")
    def plugin_sections(self) -> Self:
        for name, section in (self.model_extra or {}).items():
            if not isinstance(section, dict):
                raise ValueError(f"transports.{name} must be a map of the plugin's options")
        return self

    def plugins(self) -> dict[str, dict[str, Any]]:
        """The plugin transport sections that are enabled; enabled defaults to true."""
        return {
            name: {key: value for key, value in section.items() if key != "enabled"}
            for name, section in (self.model_extra or {}).items()
            if section.get("enabled", True)
        }


class DocsConfig(BaseModel):
    model_config = ConfigDict(extra="forbid")

    openapi: bool = True
    asyncapi: bool = False


class ObservabilityConfig(BaseModel):
    model_config = ConfigDict(extra="forbid")

    metrics: bool = False
    logs: Literal["text", "pretty", "json"] = "text"
    device_values: bool = since("1.2", True)


class ProjectConfig(BaseModel):
    model_config = ConfigDict(populate_by_name=True, extra="forbid")

    schema_: Literal["dkoi.project/v1"] = Field(alias="schema")
    name: str
    runtime: RuntimeConfig = Field(default_factory=RuntimeConfig)
    profiles: ProfileConfig = Field(default_factory=ProfileConfig)
    devices: DevicePathConfig = Field(default_factory=DevicePathConfig)
    scenarios: ScenarioPathConfig = Field(default_factory=ScenarioPathConfig)
    transports: TransportsConfig = Field(default_factory=TransportsConfig)
    docs: DocsConfig = Field(default_factory=DocsConfig)
    observability: ObservabilityConfig = Field(default_factory=ObservabilityConfig)
    validation: Literal["standard", "strict"] = since("1.1", "standard")


JSON_SCHEMA_KINDS: dict[str, type[BaseModel]] = {
    "device": DeviceConfig,
    "scenario": ScenarioConfig,
    "project": ProjectConfig,
}


def v1_json_schema(kind: str) -> dict[str, Any]:
    """The JSON Schema of a v1 file, for editor completion. Fields added after 1.0 carry a since keyword."""
    model = JSON_SCHEMA_KINDS[kind]
    return {
        "$schema": "https://json-schema.org/draft/2020-12/schema",
        "$id": f"https://raw.githubusercontent.com/aidrecabrera/dkoi/main/jsonschema/dkoi.{kind}.v1.json",
        **model.model_json_schema(by_alias=True),
        "title": f"dkoi.{kind}/v1",
    }
