"""Small HTTP API used to demonstrate a real build-and-deploy pipeline.

Routes
    GET  /healthz          liveness, never touches the database
    GET  /readyz           readiness, checks the database
    GET  /api/items        list the newest items
    POST /api/items        create an item
    GET  /api/items/{id}   read one item
"""
from __future__ import annotations

import asyncio
import logging
import os
import time
import uuid
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

import db
from logging_setup import configure_logging

SERVICE_NAME = os.environ.get("SERVICE_NAME", "devops-pipeline-demo-api")
SERVICE_VERSION = os.environ.get("SERVICE_VERSION", "dev")
SCHEMA_RETRIES = int(os.environ.get("DB_SCHEMA_RETRIES", "5"))
SCHEMA_RETRY_DELAY_SECONDS = float(os.environ.get("DB_SCHEMA_RETRY_DELAY_SECONDS", "2"))

configure_logging(os.environ.get("LOG_LEVEL", "INFO"))
log = logging.getLogger("api")


@asynccontextmanager
async def lifespan(app: FastAPI):
    log.info("service starting", extra={"version": SERVICE_VERSION})
    for attempt in range(1, SCHEMA_RETRIES + 1):
        try:
            await db.init_schema()
            log.info("database schema ready", extra={"attempt": attempt})
            break
        except Exception as exc:  # noqa: BLE001 - any failure means "try again"
            log.warning(
                "database not ready",
                extra={"attempt": attempt, "max_attempts": SCHEMA_RETRIES, "error": str(exc)},
            )
            if attempt == SCHEMA_RETRIES:
                log.error("schema init gave up; /readyz stays red until the database answers")
                break
            await asyncio.sleep(SCHEMA_RETRY_DELAY_SECONDS)
    yield
    log.info("service stopping")


app = FastAPI(title="devops-pipeline-demo API", version=SERVICE_VERSION, lifespan=lifespan)


class ItemIn(BaseModel):
    name: str = Field(min_length=1, max_length=200)


@app.middleware("http")
async def request_context(request: Request, call_next):
    request_id = request.headers.get("x-request-id") or str(uuid.uuid4())
    started = time.perf_counter()
    try:
        response = await call_next(request)
    except Exception:
        duration_ms = round((time.perf_counter() - started) * 1000, 2)
        log.exception(
            "request failed",
            extra={
                "request_id": request_id,
                "method": request.method,
                "path": request.url.path,
                "status": 500,
                "duration_ms": duration_ms,
            },
        )
        return JSONResponse(
            status_code=500,
            content={"detail": "internal server error", "request_id": request_id},
            headers={"x-request-id": request_id},
        )
    duration_ms = round((time.perf_counter() - started) * 1000, 2)
    log.info(
        "request completed",
        extra={
            "request_id": request_id,
            "method": request.method,
            "path": request.url.path,
            "status": response.status_code,
            "duration_ms": duration_ms,
        },
    )
    response.headers["x-request-id"] = request_id
    return response


def _database_unavailable(exc: Exception) -> JSONResponse:
    log.warning("database call failed", extra={"error": str(exc)})
    return JSONResponse(status_code=503, content={"detail": "database unavailable"})


@app.get("/healthz")
async def healthz():
    return {"status": "ok", "version": SERVICE_VERSION}


@app.get("/readyz")
async def readyz():
    try:
        await db.ping()
    except Exception as exc:  # noqa: BLE001
        log.warning("readiness check failed", extra={"error": str(exc)})
        return JSONResponse(
            status_code=503,
            content={"status": "not ready", "database": "unavailable"},
        )
    return {"status": "ready", "database": "ok"}


@app.get("/api/items")
async def list_items(limit: int = 50):
    if limit < 1 or limit > 200:
        return JSONResponse(status_code=422, content={"detail": "limit must be between 1 and 200"})
    try:
        items = await db.list_items(limit)
    except Exception as exc:  # noqa: BLE001
        return _database_unavailable(exc)
    return {"items": items, "count": len(items)}


@app.post("/api/items", status_code=201)
async def create_item(payload: ItemIn):
    try:
        item = await db.create_item(payload.name)
    except Exception as exc:  # noqa: BLE001
        return _database_unavailable(exc)
    log.info("item created", extra={"item_id": item["id"]})
    return item


@app.get("/api/items/{item_id}")
async def get_item(item_id: int):
    try:
        item = await db.get_item(item_id)
    except Exception as exc:  # noqa: BLE001
        return _database_unavailable(exc)
    if item is None:
        return JSONResponse(status_code=404, content={"detail": "item not found"})
    return item
