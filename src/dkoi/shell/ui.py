from pathlib import Path

from fastapi import APIRouter
from fastapi.responses import FileResponse, RedirectResponse, Response

from dkoi.shell.problems import problem

UI_DIR = Path(__file__).resolve().parent.parent / "ui"


def build_ui_router(folder: Path = UI_DIR) -> APIRouter:
    router = APIRouter(include_in_schema=False)

    @router.get("/ui")
    async def ui_root() -> Response:
        return RedirectResponse("/ui/")

    @router.get("/ui/{path:path}")
    async def ui(path: str) -> Response:
        index = folder / "index.html"
        if not index.is_file():
            return problem(404, "the console is not built; run: cd console && npm run build:ui")
        target = (folder / path).resolve()
        if path and target.is_file() and target.is_relative_to(folder.resolve()):
            return FileResponse(target)
        return FileResponse(index)

    return router
