from __future__ import annotations

from contextlib import asynccontextmanager

import logging

from fastapi import FastAPI, Request
from fastapi.exception_handlers import request_validation_exception_handler
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from .auth import hash_password
from .config import settings
from .db import connect, disconnect, pool
from .routers import ingest, query, sensors, users

# Reject oversized bodies before parsing — an ingest batch of 1000 signals is well
# under this; anything larger is abuse, not a real upload.
_MAX_BODY_BYTES = 5 * 1024 * 1024


async def _bootstrap_admin() -> None:
    """Seed the first admin account only when the users table is empty."""
    count = await pool().fetchval("SELECT count(*) FROM users")
    if count == 0:
        if len(settings.admin_password) < 8:
            print("[auth] ADMIN_PASSWORD not set (min 8 chars) — no admin seeded. Run ./setup.sh.")
            return
        await pool().execute(
            "INSERT INTO users (username, password_hash, is_admin) VALUES ($1, $2, TRUE)",
            settings.admin_user,
            hash_password(settings.admin_password),
        )
        print(f"[auth] seeded initial admin '{settings.admin_user}'")


@asynccontextmanager
async def lifespan(app: FastAPI):
    await connect()
    await _bootstrap_admin()
    yield
    await disconnect()


app = FastAPI(
    title="Heimdall Ingest & Query API",
    version="1.0.0",
    description="Passive signal & drone tracking backend.",
    lifespan=lifespan,
)


# The uvicorn access log only shows "422" with no field detail, so a rejected ingest
# batch is undiagnosable from logs alone; surface which field/value failed (truncated —
# raw_payload blobs can be huge).
_val_logger = logging.getLogger("uvicorn.error")


@app.exception_handler(RequestValidationError)
async def log_validation_error(request: Request, exc: RequestValidationError):
    errs = [
        {
            "loc": e.get("loc"),
            "msg": e.get("msg"),
            "type": e.get("type"),
            "input": repr(e.get("input"))[:300],
        }
        for e in exc.errors()[:10]
    ]
    _val_logger.warning("[422] %s %s -> %s", request.method, request.url.path, errs)
    return await request_validation_exception_handler(request, exc)


@app.middleware("http")
async def limit_body_size(request: Request, call_next):
    cl = request.headers.get("content-length")
    if cl is not None and cl.isdigit() and int(cl) > _MAX_BODY_BYTES:
        return JSONResponse({"detail": "Request body too large"}, status_code=413)
    return await call_next(request)


# CORS: the desktop app runs from an Electron file:// origin (Origin: null) or the Vite
# dev server. Reads require credentials anyway, so this only shapes browser access.
app.add_middleware(
    CORSMiddleware,
    # 5174 = the Jed 2 clone desktop (~/Desktop/Vibe Coding/jed-clone), which shares this backend.
    allow_origins=[
        "http://127.0.0.1:5173", "http://localhost:5173", "http://localhost:4173",
        "http://127.0.0.1:5174", "http://localhost:5174",
    ],
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(ingest.router)
app.include_router(sensors.router)
app.include_router(query.router)
app.include_router(users.router)


@app.get("/healthz", tags=["health"])
async def healthz():
    from .db import pool

    ok = await pool().fetchval("SELECT 1")
    return {"status": "ok", "db": ok == 1}
