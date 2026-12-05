import asyncio
import hmac
from pathlib import Path
from datetime import UTC, datetime
from typing import Any, cast

from dkoi.core.adapters import TransportDocs
from dkoi.core.engine import Engine
from dkoi.core.opcua import OpcUaNode, build_opcua_nodes

from asyncua.ua.status_codes import StatusCodes
from asyncua import ua
from asyncua.ua.attribute_ids import AttributeIds
from asyncua.ua.object_ids import ObjectIds
from asyncua.ua.uaerrors import UaStatusCodeError
from asyncua.common.node import Node
from asyncua.crypto.permission_rules import User, UserRole
from asyncua.server.user_managers import UserManager
from asyncua.server.server import Server

_CASTS: dict[str, Any] = {"Double": float, "Float": float, "Boolean": bool, "String": str}
_DEFAULTS: dict[str, Any] = {"Double": 0.0, "Float": 0.0, "Boolean": False, "String": ""}
_UNITS_NAMESPACE = "http://www.opcfoundation.org/UA/units/un/cefact"


def _variant(data_type: str, value: Any, states: tuple[str, ...] | None = None) -> "ua.Variant":
    kind = getattr(ua.VariantType, data_type)
    if states and data_type == "UInt32":  # a MultiStateDiscreteType holds the index of the state
        value = states.index(value) if value in states else 0
    try:
        coerced = _CASTS.get(data_type, lambda v: int(round(float(v))))(value)
    except (TypeError, ValueError, OverflowError):
        coerced = _DEFAULTS.get(data_type, 0)
    return ua.Variant(coerced, kind)


def _from_variant(item: OpcUaNode, value: Any) -> Any:
    if item.states and item.data_type == "UInt32" and isinstance(value, int) and 0 <= value < len(item.states):
        return item.states[value]
    return value


_POLICIES = {
    "none": ua.SecurityPolicyType.NoSecurity,
    "basic256sha256_sign": ua.SecurityPolicyType.Basic256Sha256_Sign,
    "basic256sha256_sign_encrypt": ua.SecurityPolicyType.Basic256Sha256_SignAndEncrypt,
}


class _PasswordUsers(UserManager):
    """Sign-in with a user name and password, and anonymous sign-in only when allowed."""

    def __init__(self, users: dict[str, str], anonymous: bool) -> None:
        self.users = users
        self.anonymous = anonymous

    def get_user(
        self,
        iserver: Any,  # noqa: ARG002 - the signature of asyncua's UserManager
        username: str | None = None,
        password: str | None = None,
        certificate: Any = None,  # noqa: ARG002
    ) -> User | None:
        if username is None:
            return User(role=UserRole.User) if self.anonymous else None
        expected = self.users.get(username)
        if expected is not None and password is not None and hmac.compare_digest(password.encode(), expected.encode()):
            return User(role=UserRole.User)
        return None


APPLICATION_URI = "urn:dkoi:server"


def _source_time(ts: float) -> "ua.DateTime":
    return cast("ua.DateTime", datetime.fromtimestamp(ts, UTC))


class OpcUaServer:
    name = "opcua"
    connects = True

    def __init__(
        self,
        engine: Engine,
        endpoint: str = "opc.tcp://0.0.0.0:4840",
        namespace: str = "urn:dkoi",
        security: list[str] | None = None,
        users: dict[str, str] | None = None,
        anonymous: bool = True,
        certificate_dir: Path | None = None,
    ) -> None:
        """users maps each user name to its password. Without users and with only none, the server is
        the default: NoSecurity and anonymous sign-in."""
        self.engine = engine
        self.endpoint = endpoint
        self.namespace = namespace
        self.security = security or ["none"]
        self.users = users or {}
        self.anonymous = anonymous
        self.certificate_dir = certificate_dir or Path(".dkoi/opcua")
        self.nodes = build_opcua_nodes(engine, namespace)
        self.ready = asyncio.Event()
        manager = _PasswordUsers(self.users, anonymous) if self.users or not anonymous else None
        self._server = Server(user_manager=manager)
        self._values: list[tuple[Node, OpcUaNode]] = []
        self._controls: dict[Node, tuple[OpcUaNode, Any]] = {}
        self._internal = False

    def docs(self) -> TransportDocs:
        return TransportDocs(
            name=self.name,
            transport="opcua",
            details={"endpoint": self.endpoint, "namespace": self.namespace, "nodes": len(self.nodes)},
        )

    async def start(self) -> None:
        await self._server.init()
        self._server.set_endpoint(self.endpoint)
        self._server.set_server_name("dkoi")
        self._server.set_security_policy([_POLICIES[name] for name in self.security])
        if any(name != "none" for name in self.security):
            await self._load_certificate()
        tokens: list[type] = [ua.AnonymousIdentityToken] if self.anonymous else []
        if self.users:
            tokens.append(ua.UserNameIdentityToken)
        self._server.set_identity_tokens(tokens)
        index = await self._server.register_namespace(self.namespace)
        created: dict[str, Node] = {}
        for item in self.nodes:  # the map lists each parent before its children
            parent = created[item.parent] if item.parent else self._server.nodes.objects
            created[item.node_id] = await self._add(parent, index, item)
        subscription = self.engine.bus.subscribe(self.name)
        try:
            async with self._server:
                self.ready.set()
                subscription.stats.connected = True
                await self._sync(frozenset())
                while True:
                    event = await subscription.get()
                    await self._sync(event.offline, event.ts)
                    subscription.stats.messages += len(event.samples)
        finally:
            subscription.stats.connected = False
            subscription.close()

    async def stop(self) -> None:
        self.ready.clear()

    async def _load_certificate(self) -> None:
        """Use the key and certificate in certificate_dir, made self-signed the first time."""
        from cryptography.x509.oid import ExtendedKeyUsageOID
        from asyncua.crypto.cert_gen import setup_self_signed_certificate

        self.certificate_dir.mkdir(mode=0o700, parents=True, exist_ok=True)
        self.certificate_dir.chmod(0o700)  # mkdir leaves an existing folder as it was
        key, cert = self.certificate_dir / "server-key.pem", self.certificate_dir / "server-cert.der"
        host = self.endpoint.split("://", 1)[-1].rsplit(":", 1)[0] or "localhost"
        await setup_self_signed_certificate(
            key,
            cert,
            APPLICATION_URI,
            host,
            [ExtendedKeyUsageOID.SERVER_AUTH],
            {"commonName": "dkoi", "organizationName": "dkoi"},
        )
        key.chmod(0o600)  # the private key; asyncua writes it readable by everyone
        # clients check that the server's URI is the one in its certificate
        await self._server.set_application_uri(APPLICATION_URI)
        self._server.set_server_name("dkoi")
        await self._server.load_certificate(cert)
        await self._server.load_private_key(key)

    async def _add(self, parent: Node, index: int, item: OpcUaNode) -> Node:
        node_id = ua.NodeId(ua.String(item.path), ua.Int16(index))
        name = ua.QualifiedName(item.browse_name, index)
        if item.node_class == "object":
            return await parent.add_object(node_id, name)
        device, _, control = item.source.partition(".controls.") if item.source else ("", "", "")
        if item.node_class == "method":
            return await parent.add_method(node_id, name, self._command(device, control), [], [])
        data_type = item.data_type or "String"
        variant = _variant(data_type, self._read(item), item.states)
        if item.type_definition:
            node = await self._add_typed(parent, node_id, name, variant, item, index)
        else:
            node = await parent.add_variable(node_id, name, variant)
        if item.access == "write":
            await node.set_writable()
            self._server.set_attribute_value_setter(node.nodeid, self._control_setter(item))
            self._controls[node] = (item, None)
        else:
            self._values.append((node, item))
        return node

    async def _add_typed(
        self,
        parent: Node,
        node_id: "ua.NodeId",
        name: "ua.QualifiedName",
        variant: "ua.Variant",
        item: OpcUaNode,
        index: int,
    ) -> Node:
        add = ua.AddNodesItem()
        add.RequestedNewNodeId = node_id
        add.BrowseName = name
        add.NodeClass = ua.NodeClass.Variable
        add.ParentNodeId = parent.nodeid
        add.ReferenceTypeId = ua.NodeId(ua.Int32(ObjectIds.HasComponent))
        add.TypeDefinition = ua.NodeId(ua.Int32(getattr(ObjectIds, str(item.type_definition))))
        attributes = ua.VariableAttributes()
        attributes.DisplayName = ua.LocalizedText(item.display_name)
        attributes.Description = ua.LocalizedText(item.display_name)
        attributes.DataType = ua.NodeId(ua.Int32(getattr(ObjectIds, item.data_type or "String")))
        attributes.Value = variant
        attributes.ValueRank = ua.ValueRank.Scalar
        add.NodeAttributes = attributes
        [result] = await parent.session.add_nodes([add])
        result.StatusCode.check()
        node = Node(parent.session, result.AddedNodeId)

        def property_id(key: str) -> "ua.NodeId":
            return ua.NodeId(ua.String(f"{item.path}/{key}"), ua.Int16(index))

        if item.type_definition == "AnalogItemType":
            low, high = item.eu_range or (0.0, 0.0)
            await node.add_property(property_id("EURange"), "EURange", ua.Range(Low=low, High=high))
            unit = ua.EUInformation(
                NamespaceUri=_UNITS_NAMESPACE,
                UnitId=-1,
                DisplayName=ua.LocalizedText(item.unit or ""),
                Description=ua.LocalizedText(item.unit or ""),
            )
            await node.add_property(property_id("EngineeringUnits"), "EngineeringUnits", unit)
        elif item.type_definition == "TwoStateDiscreteType" and item.states:
            await node.add_property(property_id("FalseState"), "FalseState", ua.LocalizedText(item.states[0]))
            await node.add_property(property_id("TrueState"), "TrueState", ua.LocalizedText(item.states[1]))
        elif item.type_definition == "MultiStateDiscreteType":
            texts = [ua.LocalizedText(state) for state in item.states or ()]
            await node.add_property(
                property_id("EnumStrings"), "EnumStrings", ua.Variant(texts, ua.VariantType.LocalizedText)
            )
        return node

    def _control_setter(self, item: OpcUaNode) -> Any:
        """Apply a client write to the control, or refuse it with the status code of the reason."""
        device, _, control = (item.source or "").partition(".controls.")

        def setter(node_data: Any, attribute: Any, data_value: "ua.DataValue") -> None:
            if self._internal:
                node_data.attributes[attribute].value = data_value
                return
            value = _from_variant(item, data_value.Value.Value if data_value.Value is not None else None)
            try:
                self.engine.devices[device].apply_control(control, value)
            except ValueError as error:
                text = str(error)
                code = StatusCodes.BadTypeMismatch if "must be" in text else StatusCodes.BadOutOfRange
                raise UaStatusCodeError(code) from error  # type: ignore[no-untyped-call]
            node_data.attributes[attribute].value = data_value
            self.engine.record_write("opcua_writes", device, {"node": item.node_id, "control": control, "value": value})

        return setter

    def _read(self, item: OpcUaNode) -> Any:
        device, _, field = (item.source or "").partition(".")
        state = self.engine.devices[device]
        if field.startswith("alarms."):
            return state.alarm_state.get(field.removeprefix("alarms."), {}).get("active", False)
        if field.startswith("controls."):
            return None
        return state.state.get(field)

    async def _sync(self, offline: frozenset[str], ts: float | None = None) -> None:
        """Copy the state into the nodes, stamped with the simulated time of the tick; a device in a dropout
        reports BadCommunicationError. Each control variable shows the control's setpoint."""
        stamp = _source_time(ts if ts is not None else self.engine.ts)
        writes: list[tuple[Node, ua.DataValue]] = []
        for node, (item, _) in self._controls.items():
            device, _, control = (item.source or "").partition(".controls.")
            setpoint = self.engine.devices[device].control_value(control)
            if setpoint is not None:
                variant = _variant(item.data_type or "String", setpoint, item.states)
                writes.append((node, ua.DataValue(variant, SourceTimestamp=stamp)))
        for node, item in self._values:
            device = (item.source or "").partition(".")[0]
            if device in offline:
                status = ua.StatusCode(ua.UInt32(StatusCodes.BadCommunicationError))
                writes.append((node, ua.DataValue(StatusCode=status, SourceTimestamp=stamp)))
                continue
            variant = _variant(item.data_type or "String", self._read(item), item.states)
            faults = self.engine.active_faults(device, "opcua_status")
            if faults and hasattr(StatusCodes, str(faults[0].code)):
                status = ua.StatusCode(ua.UInt32(getattr(StatusCodes, str(faults[0].code))))
                writes.append((node, ua.DataValue(variant, StatusCode=status, SourceTimestamp=stamp)))
                continue
            writes.append((node, ua.DataValue(variant, SourceTimestamp=stamp)))
        # one write request per tick, not one per node
        params = ua.WriteParameters()
        params.NodesToWrite = [
            ua.WriteValue(NodeId=node.nodeid, AttributeId=AttributeIds.Value, Value=value) for node, value in writes
        ]
        self._internal = True
        try:
            if params.NodesToWrite:
                await self._server.iserver.isession.write(params)
        finally:
            self._internal = False

    def _command(self, device: str, control: str) -> Any:
        def call(_parent: Any) -> list[Any]:
            self.engine.devices[device].apply_control(control, None)
            return []

        return call
