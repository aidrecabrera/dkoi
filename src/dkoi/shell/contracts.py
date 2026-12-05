from typing import Any

from fastapi import APIRouter

from dkoi.core.asyncapi import build_asyncapi_document
from dkoi.core.engine import Engine


def build_contract_router(engine: Engine) -> APIRouter:
    router = APIRouter()

    @router.get("/asyncapi.json", include_in_schema=False)
    async def get_asyncapi() -> dict[str, Any]:
        return build_asyncapi_document(engine)

    return router
