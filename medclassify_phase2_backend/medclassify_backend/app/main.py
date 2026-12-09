"""MedClassify AI - Phase 2 API.

Run:  uvicorn app.main:app --host 0.0.0.0 --port 8000
Docs: /docs (Swagger UI), /openapi.json
"""
from __future__ import annotations
import logging
import re
import sys
import time
from contextlib import asynccontextmanager
from pathlib import Path


from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from medclassify import __version__ as ENGINE_VERSION, DISCLAIMER

from .config import Settings, get_settings
from .db import init_db, make_engine
from .routers import assessments, reference
from .service import Engine

log = logging.getLogger("medclassify.api")

DESCRIPTION = f"""
Explainable, version-aware hybrid decision support for CDSCO medical device risk classification
(Medical Devices Rules, 2017).

**Flow:** `GET /api/form-spec` → `POST /api/assessments` → answer `GET /api/assessments/{{id}}/questions`
via `POST /api/assessments/{{id}}/reassess` → `POST /api/assessments/{{id}}/reviews`.

{DISCLAIMER}
"""


def _cors_kwargs(origins: list[str]) -> dict:
    exact = [o for o in origins if "*" not in o]
    wild = [re.escape(o).replace(r"\*", r"[a-zA-Z0-9-]+") for o in origins if "*" in o]
    kw = dict(allow_origins=exact, allow_credentials=False, allow_methods=["*"], allow_headers=["*"])
    if wild:
        kw["allow_origin_regex"] = "^(" + "|".join(wild) + ")$"
    return kw


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or get_settings()

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        t = time.time()
        app.state.settings = settings
        app.state.db_engine = make_engine(settings.database_url)
        app.state.sessionmaker = init_db(app.state.db_engine)
        app.state.engine = Engine(settings)
        log.info("engine loaded in %.1fs", time.time() - t)
        yield
        app.state.db_engine.dispose()

    app = FastAPI(title="MedClassify AI API", version=ENGINE_VERSION, description=DESCRIPTION, lifespan=lifespan)
    app.add_middleware(CORSMiddleware, **_cors_kwargs(settings.cors_origins))

    @app.exception_handler(Exception)
    async def unhandled(request: Request, exc: Exception):
        log.exception("unhandled error on %s", request.url.path)
        return JSONResponse(status_code=500, content={"detail": "Internal error", "error": type(exc).__name__})

    app.include_router(reference.public)
    app.include_router(reference.router)
    app.include_router(assessments.router)
    return app


app = create_app()
