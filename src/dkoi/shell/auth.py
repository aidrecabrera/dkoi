import hmac
import json
from typing import Any
from urllib.parse import parse_qs

TOKEN_ENV = "DKOI_API_TOKEN"
OPEN_PATHS = ("/health", "/ui")


class TokenAuth:
    def __init__(self, app: Any, token: str) -> None:
        self.app = app
        self.token = token

    def _authorized(self, scope: dict[str, Any]) -> bool:
        headers = {key.decode("latin-1").lower(): value.decode("latin-1") for key, value in scope.get("headers", [])}
        given = headers.get("authorization", "")
        expected = self.token.encode()
        # compare bytes: compare_digest refuses str with non-ASCII text, and a 500 is not a 401
        if given.lower().startswith("bearer "):
            return hmac.compare_digest(given[7:].strip().encode("latin-1"), expected)
        if scope["type"] != "websocket":
            return False  # a token in a plain URL lands in access logs and browser history
        query = parse_qs(scope.get("query_string", b"").decode("latin-1"))
        return any(hmac.compare_digest(value.encode(), expected) for value in query.get("token", []))

    async def __call__(self, scope: dict[str, Any], receive: Any, send: Any) -> None:
        path = scope.get("path", "")
        open_path = any(path == item or path.startswith(item + "/") for item in OPEN_PATHS)
        if scope["type"] not in ("http", "websocket") or open_path or scope.get("method") == "OPTIONS":
            await self.app(scope, receive, send)
            return
        if self._authorized(scope):
            await self.app(scope, receive, send)
            return
        if scope["type"] == "websocket":
            await send({"type": "websocket.close", "code": 1008})
            return
        body = json.dumps(
            {
                "type": "about:blank",
                "title": "Unauthorized",
                "status": 401,
                "detail": f"set Authorization: Bearer with {TOKEN_ENV}",
            }
        ).encode()
        await send(
            {
                "type": "http.response.start",
                "status": 401,
                "headers": [
                    (b"content-type", b"application/problem+json"),
                    (b"www-authenticate", b"Bearer"),
                    (b"content-length", str(len(body)).encode()),
                ],
            }
        )
        await send({"type": "http.response.body", "body": body})
