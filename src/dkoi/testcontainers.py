import json
import time
import urllib.request
from pathlib import Path
from typing import Any

from testcontainers.core.container import DockerContainer

IMAGE = "ghcr.io/aidrecabrera/dkoi:latest"
REST_PORT = 8000
MODBUS_PORT = 5020
OPCUA_PORT = 4840


class DkoiContainer(DockerContainer):
    def __init__(
        self,
        project_dir: str | Path,
        image: str = IMAGE,
        opcua: bool = False,
        startup_timeout: float = 60.0,
        **kwargs: Any,
    ) -> None:
        super().__init__(image, **kwargs)
        self.startup_timeout = startup_timeout
        command = ["dkoi", "serve", "/project", "--host", "0.0.0.0", "--port", str(REST_PORT)]
        command += ["--modbus-port", str(MODBUS_PORT)]
        ports = [REST_PORT, MODBUS_PORT]
        if opcua:
            command += ["--opcua-endpoint", f"opc.tcp://0.0.0.0:{OPCUA_PORT}"]
            ports.append(OPCUA_PORT)
        self.with_volume_mapping(str(Path(project_dir).resolve()), "/project", "ro")
        self.with_kwargs(entrypoint=command)
        self.with_exposed_ports(*ports)

    def get_rest_url(self) -> str:
        return f"http://{self.get_container_host_ip()}:{self.get_exposed_port(REST_PORT)}"

    def get_modbus_port(self) -> int:
        return int(self.get_exposed_port(MODBUS_PORT))

    def get_opcua_endpoint(self) -> str:
        return f"opc.tcp://{self.get_container_host_ip()}:{self.get_exposed_port(OPCUA_PORT)}"

    def start(self) -> "DkoiContainer":
        super().start()
        deadline = time.monotonic() + self.startup_timeout
        last: Exception | None = None
        while time.monotonic() < deadline:
            try:
                with urllib.request.urlopen(f"{self.get_rest_url()}/health", timeout=2) as response:
                    if json.load(response).get("status") == "ok":
                        return self
            except (OSError, ValueError) as error:
                last = error
            time.sleep(0.25)
        logs = self.get_logs()
        raise TimeoutError(f"dkoi did not report ok within {self.startup_timeout:g}s ({last}); logs: {logs}")
