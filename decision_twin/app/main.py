from __future__ import annotations

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from decision_twin.app.api.routes.candidates import router as candidates_router
from decision_twin.app.api.routes.decision import router as decision_router
from decision_twin.app.api.routes.health import router as health_router
from decision_twin.app.api.routes.open_roles import router as open_roles_router
from decision_twin.app.core.config import get_settings
from decision_twin.app.core.errors import AppError
from decision_twin.app.core.logging import configure_logging

settings = get_settings()
configure_logging(settings.log_level)

app = FastAPI(
    title=settings.app_name,
    version=settings.app_version,
    description=(
        "Decision Twin is a multi-agent, explainable decision intelligence backend "
        "for leadership hiring and placement."
    ),
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_allow_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.exception_handler(AppError)
async def app_error_handler(_request: Request, exc: AppError) -> JSONResponse:
    return JSONResponse(
        status_code=exc.status_code,
        content={"detail": exc.message, "code": exc.code},
    )


app.include_router(health_router)
app.include_router(candidates_router)
app.include_router(open_roles_router)
app.include_router(decision_router)
