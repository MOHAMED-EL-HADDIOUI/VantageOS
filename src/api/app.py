"""FastAPI application factory sharing one domain runtime."""

from __future__ import annotations

from contextlib import asynccontextmanager, suppress
from pathlib import Path
from typing import Any

from fastapi import FastAPI, WebSocket
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from multimodal_os import MultimodalOS
from src.api.routes import router
from src.api.websocket import session_websocket

STATIC_DIR = Path(__file__).parent / "static"


def create_app(runtime: Any | None = None):  # type: ignore[no-untyped-def]
    @asynccontextmanager
    async def lifespan(app: FastAPI):  # type: ignore[no-untyped-def]
        app.state.runtime = runtime or MultimodalOS()
        if getattr(app.state.runtime, "_initialized", False) is False:
            await app.state.runtime.initialize()
        yield
        with suppress(Exception):
            await app.state.runtime.shutdown()

    app = FastAPI(title="VantageOS API", version="1.0.0", lifespan=lifespan)
    app.include_router(router)

    if STATIC_DIR.exists():
        app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")

        @app.get("/", include_in_schema=False)
        async def index() -> FileResponse:
            return FileResponse(str(STATIC_DIR / "index.html"))

    @app.websocket("/ws/sessions/{session_id}")
    async def ws_session(websocket: WebSocket, session_id: str) -> None:
        await session_websocket(websocket, session_id, websocket.app.state.runtime)

    return app


def main() -> None:
    import uvicorn

    from src.core.config import Settings

    settings = Settings.load({})
    uvicorn.run(
        "src.api.app:create_app",
        factory=True,
        host=settings.api_host,
        port=settings.api_port,
    )
