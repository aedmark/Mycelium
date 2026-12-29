"""Only Mycelium's own pages may change anything.

The apps have no login: being on this computer is the whole key. But any website open in the browser is on this
computer too, and may post to a local port without reading the answer. That is enough to erase a chat, so a request
that changes something is refused when the browser says it came from another page. Tools such as curl send no
Origin and are left alone.
"""

from __future__ import annotations

from urllib.parse import urlsplit

from starlette.responses import JSONResponse

_READS = {"GET", "HEAD", "OPTIONS"}


class SameOriginOnly:
    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] == "http" and scope["method"] not in _READS:
            headers = dict(scope["headers"])
            origin = headers.get(b"origin")
            host = headers.get(b"host", b"").decode("latin-1").casefold()
            # "null" (a sandboxed frame or a local file) has no host, so it is refused too.
            if origin is not None and urlsplit(origin.decode("latin-1")).netloc.casefold() != host:
                refusal = JSONResponse({"error": "That request came from another website, so nothing was changed."},
                                       status_code=403)
                return await refusal(scope, receive, send)
        await self.app(scope, receive, send)
