"""Refuses oversized requests before they use up memory."""
from fastapi import HTTPException
from fastapi.responses import JSONResponse

MAX_JSON = 1024 * 1024
MAX_UPLOAD = 11 * 1024 * 1024  # a 10 MB file plus the form around it
TOO_BIG = "That request is too big."


class BodyLimit:
    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        limit = MAX_UPLOAD if scope["path"] == "/upload" else MAX_JSON
        length = dict(scope["headers"]).get(b"content-length", b"")
        if length.isdigit() and int(length) > limit:
            return await JSONResponse({"detail": TOO_BIG}, 413)(scope, receive, send)

        # The stated length can be missing, so count what arrives too
        seen = 0

        async def counted():
            nonlocal seen
            message = await receive()
            seen += len(message.get("body", b""))
            if seen > limit:
                raise HTTPException(status_code=413, detail=TOO_BIG)
            return message

        await self.app(scope, counted, send)
