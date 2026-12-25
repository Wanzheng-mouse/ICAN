"""ICAN Unmanned Warehouse API — application assembly.

Phase-2 refactor (M4/M5, 2026-07-26): every HTTP and WebSocket route handler
was extracted into ``app/routers/*`` (and ``app/ws/*`` for the websocket
transport + connection manager). This module now owns only application wiring —
FastAPI app creation, CORS/rate-limit middleware, exception handlers, the
lifespan seed routine, and router registration. Request/response behaviour is
byte-for-byte preserved versus the pre-split ``main.py``.
"""

from __future__ import annotations

from contextlib import asynccontextmanager
from logging import getLogger
from typing import Any
from uuid import uuid4

from fastapi import FastAPI, HTTPException, Request
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.core.config import settings
from app.core.logging import configure_logging
from app.database import SessionLocal
from app.domain import (
    seed_notifications,
    seed_project_memberships,
    seed_resources,
    seed_scenario_versions,
    seed_templates,
    seed_users,
)
from app.middleware.rate_limit import RateLimitMiddleware
from app.middleware.request_context import RequestContextMiddleware
from app.migrations import upgrade_database
from app.models import (
    AuthToken,
    PasswordResetToken,
)

# Routers — each module owns one domain's handlers.
from app.routers import (
    audit,
    auth,
    blueprints,
    business,
    dashboard,
    evolution_system,
    evolutions,
    generation,
    health,
    notifications,
    orchestration,
    projects,
    reports,
    requirements,
    resource,
    scenarios,
    search,
    simulations,
    templates,
    ws,
)
from app.services.llm_analysis import (
    analyze_with_agnes,  # noqa: F401  (re-export: test seam / extension point)
)
from app.services.runtime_scheduler import runtime_scheduler
from app.shared import _utcnow

configure_logging(settings)


# ---- Error envelope --------------------------------------------------------


def _error_envelope(
    status_code: int, code: str, detail: Any, request_id: str | None = None
) -> JSONResponse:
    body: dict[str, Any] = {"code": code, "detail": detail}
    if request_id:
        body["request_id"] = request_id
    return JSONResponse(status_code=status_code, content=body)


# ---- Lifespan -------------------------------------------------------------


@asynccontextmanager
async def lifespan(_: FastAPI):
    upgrade_database()
    with SessionLocal() as db:
        seed_templates(db)
        seed_resources(db)
        seed_users(db)
        seed_notifications(db)
        seed_project_memberships(db)
        seed_scenario_versions(db)
        db.query(AuthToken).filter(AuthToken.expires_at < _utcnow()).delete()
        db.query(PasswordResetToken).filter(PasswordResetToken.used.is_(False)).delete()
        # 后台任务恢复：上次进程崩溃遗留的 queued/analyzing 任务标记为 failed
        # （无外部 Worker 接管，避免用户永久看到"分析中"）
        from app.models import GenerationJob

        db.query(GenerationJob).filter(
            GenerationJob.status.in_(["queued", "analyzing"])
        ).update(
            {
                "status": "failed",
                "analysis": {
                    "summary": "服务重启导致分析任务中断，请重新发起分析",
                    "analysis_method": "interrupted",
                    "confidence": 0,
                },
            },
            synchronize_session=False,
        )
        db.commit()

    # 密码重置可达性自检：未配置 SMTP 且不允许回显凭据时，重置链接既发不出
    # 邮件、也拿不到 token，整个"忘记密码"链路是死的。这里显式告警而不是静默。
    if not settings.smtp_host and not settings.expose_reset_token:
        getLogger("ican.startup").warning(
            "password_reset_unavailable: 未配置 SMTP 且 ICAN_EXPOSE_RESET_TOKEN=false，"
            "密码重置邮件无法投递且凭据不回显，忘记密码功能不可用。"
            "请配置 ICAN_SMTP_*，或在非生产环境设置 ICAN_EXPOSE_RESET_TOKEN=true。"
        )

    await runtime_scheduler.start()
    try:
        yield
    finally:
        await runtime_scheduler.stop()


app = FastAPI(
    title="ICAN Unmanned Warehouse API",
    version="0.6.0",
    description="ICAN 无人仓仿真决策平台 API：覆盖认证、项目、场景、仿真、进化、报告与审计闭环。",
    lifespan=lifespan,
)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.origin_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)
app.add_middleware(RateLimitMiddleware, default_limit=settings.rate_limit_per_minute, auth_limit=settings.auth_rate_limit_per_minute)
# Outermost middleware: every response (including 429 / 4xx / 5xx produced by
# inner middleware and exception handlers) carries a correlatable X-Request-ID.
app.add_middleware(RequestContextMiddleware)


# ---- Exception handlers ---------------------------------------------------


@app.exception_handler(RequestValidationError)
async def validation_exception_handler(
    request: Request, exc: RequestValidationError
) -> JSONResponse:
    request_id = (
        getattr(request.state, "request_id", None)
        or request.headers.get("X-Request-ID")
        or str(uuid4())
    )
    errors = jsonable_encoder(exc.errors())
    return JSONResponse(
        status_code=422,
        content={
            "code": "UNPROCESSABLE_ENTITY",
            "detail": errors,
            "errors": errors,
            "request_id": request_id,
        },
    )


@app.exception_handler(HTTPException)
async def http_exception_handler(request: Request, exc: HTTPException) -> JSONResponse:
    request_id = (
        getattr(request.state, "request_id", None)
        or request.headers.get("X-Request-ID")
        or str(uuid4())
    )
    if isinstance(exc.detail, dict):
        return JSONResponse(
            status_code=exc.status_code,
            content={
                "code": exc.detail.get("code", "ERROR"),
                "detail": exc.detail,
                "request_id": request_id,
            },
        )
    return _error_envelope(
        exc.status_code,
        {
            401: "UNAUTHORIZED",
            403: "FORBIDDEN",
            404: "NOT_FOUND",
            409: "CONFLICT",
            422: "UNPROCESSABLE_ENTITY",
        }.get(exc.status_code, "ERROR"),
        exc.detail,
        request_id,
    )


# ---- Router registration --------------------------------------------------

app.include_router(health.router)
app.include_router(auth.router)
app.include_router(templates.router)
app.include_router(projects.router)
app.include_router(business.router)
app.include_router(scenarios.router)
app.include_router(simulations.router)
app.include_router(reports.router)
app.include_router(evolutions.router)
app.include_router(evolution_system.router)
app.include_router(resource.router)
app.include_router(generation.router)
app.include_router(requirements.router)
app.include_router(blueprints.router)
app.include_router(search.router)
app.include_router(dashboard.router)
app.include_router(notifications.router)
app.include_router(audit.router)
app.include_router(orchestration.router)
app.include_router(ws.router)
