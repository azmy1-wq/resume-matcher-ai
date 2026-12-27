"""Refuse an oversized request body before it is held in memory or parsed as JSON."""

from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Message, Receive, Scope, Send


class BodyLimitMiddleware:
    """Answer 422, like the API's other size limits, when a body is over ``max_bytes``.

    Bytes are counted as they arrive, because Content-Length can be missing. The rest of a body
    that is too large is read and thrown away, up to ``drain_bytes``: closing the connection
    while the client is still sending can make it lose the answer.
    """

    def __init__(self, app: ASGIApp, max_bytes: int, drain_bytes: int = 10_000_000) -> None:
        self.app = app
        self.max_bytes = max_bytes
        self.drain_bytes = drain_bytes

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        messages: list[Message] = []
        size, more = 0, True
        while more and size <= self.drain_bytes:
            message = await receive()
            size += len(message.get("body", b""))
            more = message.get("more_body", False)
            if size <= self.max_bytes:
                messages.append(message)
            else:
                messages.clear()

        if size > self.max_bytes:
            error = {
                "type": "body_too_large",
                "loc": ["body"],
                "msg": f"Request body must be at most {self.max_bytes} bytes",
            }
            await JSONResponse({"detail": [error]}, status_code=422)(scope, receive, send)
            return

        async def replay() -> Message:
            return messages.pop(0) if messages else await receive()

        await self.app(scope, replay, send)
