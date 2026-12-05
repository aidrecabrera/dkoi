from pathlib import Path

from fastapi import FastAPI
from fastapi.testclient import TestClient

from dkoi.shell.ui import build_ui_router


def _client(folder: Path) -> TestClient:
    app = FastAPI()
    app.include_router(build_ui_router(folder))
    return TestClient(app)


def _build(tmp_path: Path) -> Path:
    folder = tmp_path / "ui"
    (folder / "_app").mkdir(parents=True)
    (folder / "index.html").write_text("<html>console</html>")
    (folder / "_app" / "start.js").write_text("console.log(1)")
    (tmp_path / "secret.txt").write_text("not served")
    return folder


def test_a_file_of_the_build_is_served_with_its_type(tmp_path: Path) -> None:
    response = _client(_build(tmp_path)).get("/ui/_app/start.js")
    assert response.text == "console.log(1)" and "javascript" in response.headers["content-type"]


def test_a_console_route_returns_the_app_so_a_reload_works(tmp_path: Path) -> None:
    client = _client(_build(tmp_path))
    assert client.get("/ui/devices/pump_01").text == "<html>console</html>"
    assert client.get("/ui", follow_redirects=False).headers["location"] == "/ui/"


def test_no_file_outside_the_build_is_served(tmp_path: Path) -> None:
    client = _client(_build(tmp_path))
    assert client.get("/ui/..%2fsecret.txt").text == "<html>console</html>"


def test_without_a_build_it_says_how_to_make_one(tmp_path: Path) -> None:
    response = _client(tmp_path / "missing").get("/ui/")
    assert response.status_code == 404 and "npm run build:ui" in response.json()["detail"]
