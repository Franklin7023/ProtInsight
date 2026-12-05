from pathlib import Path

from fastapi import FastAPI, HTTPException
from starlette.responses import FileResponse
from starlette.staticfiles import StaticFiles


class VersionedAssets(StaticFiles):
    async def get_response(self, path, scope):
        response = await super().get_response(path, scope)
        if response.status_code in (200, 304):
            response.headers["Cache-Control"] = "public, max-age=31536000, immutable"
        return response


def install_frontend(app: FastAPI, web_root: Path) -> None:
    index = web_root / "index.html"
    notices = web_root / "third-party-licenses.md"
    if not index.is_file():
        raise RuntimeError(f"Frontend build is missing at {index}")
    app.mount("/assets", VersionedAssets(directory=web_root / "assets"), name="frontend-assets")

    @app.api_route("/{path:path}", methods=["GET", "HEAD"], include_in_schema=False)
    def frontend(path: str) -> FileResponse:
        if path == notices.name:
            if not notices.is_file():
                raise HTTPException(404, "License notices not found.")
            return FileResponse(notices, media_type="text/plain", headers={"Cache-Control": "no-cache"})
        if path.split("/", 1)[0] in {"api", "assets"}:
            raise HTTPException(404, "Resource not found.")
        return FileResponse(index, media_type="text/html", headers={"Cache-Control": "no-cache"})
