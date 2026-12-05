import asyncio
import socket
from collections.abc import AsyncIterator
from pathlib import Path

import pytest

pytest.importorskip("asyncua")

from asyncua import Client, ua  # noqa: E402
from asyncua.crypto.cert_gen import setup_self_signed_certificate  # noqa: E402
from cryptography.x509.oid import ExtendedKeyUsageOID  # noqa: E402

from dkoi.core.engine import Engine  # noqa: E402
from dkoi.shell.opcua_server import OpcUaServer  # noqa: E402

DEVICE = "schema: dkoi.device/v1\nid: pump\ninterval: 1s\ntelemetry:\n  flow:\n    type: float\n    generator: constant\n    value: 4.5\n"


def _free_port() -> int:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port: int = sock.getsockname()[1]
        return port


@pytest.fixture
async def secure(tmp_path: Path) -> AsyncIterator[str]:
    (tmp_path / "pump.yaml").write_text(DEVICE)
    engine = Engine()
    engine.load_path(tmp_path)
    url = f"opc.tcp://127.0.0.1:{_free_port()}"
    server = OpcUaServer(
        engine,
        url,
        security=["basic256sha256_sign_encrypt"],
        users={"operator": "s3cret"},
        anonymous=False,
        certificate_dir=tmp_path / "pki",
    )
    task = asyncio.create_task(server.start())
    await asyncio.wait_for(server.ready.wait(), 20)
    try:
        yield url
    finally:
        task.cancel()
        await asyncio.gather(task, return_exceptions=True)


async def _client(url: str, tmp_path: Path, user: str | None, password: str | None) -> Client:
    key, cert = tmp_path / "client-key.pem", tmp_path / "client-cert.der"
    await setup_self_signed_certificate(
        key, cert, "urn:dkoi:test-client", "localhost", [ExtendedKeyUsageOID.CLIENT_AUTH], {"commonName": "test client"}
    )
    client = Client(url)
    client.application_uri = "urn:dkoi:test-client"
    await client.set_security_string(f"Basic256Sha256,SignAndEncrypt,{cert},{key}")
    if user is not None:
        client.set_user(user)
        client.set_password(password or "")
    return client


async def test_a_user_signs_in_over_basic256sha256(secure: str, tmp_path: Path) -> None:
    client = await _client(secure, tmp_path, "operator", "s3cret")
    async with client:
        index = await client.get_namespace_index("urn:dkoi")
        node = client.get_node(ua.NodeId("dkoi/pump/Telemetry/flow", index))
        assert await node.read_value() == 4.5
        policies = {endpoint.SecurityPolicyUri for endpoint in await client.get_endpoints()}
    assert policies == {"http://opcfoundation.org/UA/SecurityPolicy#Basic256Sha256"}


async def test_anonymous_and_wrong_passwords_are_refused(secure: str, tmp_path: Path) -> None:
    expected = {None: ua.uaerrors.BadIdentityTokenRejected, "operator": ua.uaerrors.BadUserAccessDenied}
    for user, password in ((None, None), ("operator", "wrong")):
        client = await _client(secure, tmp_path, user, password)
        with pytest.raises(expected[user]):
            async with client:
                pass


async def test_the_server_key_is_private_and_the_uri_matches_the_certificate(secure: str, tmp_path: Path) -> None:
    pki = tmp_path / "pki"
    client = Client(secure)

    endpoints = await client.connect_and_get_server_endpoints()

    assert (pki / "server-key.pem").stat().st_mode & 0o777 == 0o600
    assert pki.stat().st_mode & 0o777 == 0o700
    assert {item.Server.ApplicationUri for item in endpoints} == {"urn:dkoi:server"}
