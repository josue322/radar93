"""FastAPI entrypoint for RADAR-93 backend."""

from __future__ import annotations

from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from .api.routes_contain import router as contain_router
from .api.routes_devices import router as devices_router
from .api.routes_scan import router as scan_router
from .config import settings
from .database import init_db
from .services import radar_engine


@asynccontextmanager
async def lifespan(_: FastAPI):
    await init_db()
    await radar_engine.start()
    try:
        yield
    finally:
        await radar_engine.stop()


app = FastAPI(
    title=settings.app_name,
    version=settings.app_version,
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(scan_router, prefix="/api")
app.include_router(devices_router, prefix="/api")
app.include_router(contain_router, prefix="/api")


@app.get("/api/health")
async def health() -> dict[str, str]:
    return {"status": "ok", "app": settings.app_name, "version": settings.app_version}


@app.websocket("/ws/radar")
async def radar_websocket(websocket: WebSocket) -> None:
    await radar_engine.register_ws(websocket)
    try:
        while True:
            msg = await websocket.receive_text()
            if msg == "ping":
                await websocket.send_json({"type": "pong"})
            elif msg == "scan":
                radar_engine.trigger_scan()
    except WebSocketDisconnect:
        radar_engine.unregister_ws(websocket)
    except Exception:
        radar_engine.unregister_ws(websocket)


FRONTEND_DIST = Path(__file__).resolve().parent.parent.parent / "frontend" / "dist"
if FRONTEND_DIST.exists():
    app.mount("/", StaticFiles(directory=str(FRONTEND_DIST), html=True), name="frontend")
