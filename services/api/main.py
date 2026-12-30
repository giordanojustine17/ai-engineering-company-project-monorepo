"""FastAPI application for the Brasaland Supplier Directory."""

from contextlib import asynccontextmanager
import logging
import os

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from fastapi.middleware.cors import CORSMiddleware
from sqlmodel import SQLModel

from config import load_service_environment
from database import engine
from models import Ingredient, IngredientEntry, IngredientExit

from routes.auth import router as auth_router
from routes.inventory import router as inventory_router
from routes.incidents import router as incidents_router
from routes.profiles import router as profiles_router
from routes.suppliers import router as suppliers_router
from routes.users import router as users_router
from seed import seed_suppliers


# Load settings before importing modules that read environment variables at
# import time (notably the auth database path).
load_service_environment()


logger = logging.getLogger(__name__)


def _frontend_origins() -> list[str]:
    """Read comma-separated development origins from the environment."""
    configured_origins = os.getenv(
        "FRONTEND_ORIGINS",
        "http://localhost:3000,http://localhost:5173",
    )
    return [origin.strip() for origin in configured_origins.split(",") if origin.strip()]


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Initialize database tables and seed suppliers when the API starts."""
    if engine is not None:
        try:
            SQLModel.metadata.create_all(engine)
        except Exception:
            logger.error("Critical inventory database initialization failed")
            raise RuntimeError(
                "Critical inventory database initialization failed"
            ) from None

    try:
        seed_suppliers()
    except (OSError, ValueError):
        logger.error(
            "Critical supplier database initialization failed; startup aborted"
        )
        raise RuntimeError(
            "Critical supplier database initialization failed"
        ) from None
    yield


app = FastAPI(
    title="Brasaland Supplier Directory API",
    description="Lightweight API for managing Brasaland suppliers.",
    lifespan=lifespan,
)


@app.exception_handler(RequestValidationError)
async def safe_request_validation_error(
    request: Request,
    exception: RequestValidationError,
) -> JSONResponse:
    """Return safe validation errors, using HTTP 400 for incident requests."""
    sensitive_fields = {"password", "new_password",
                        "current_password", "token"}
    errors = []
    for error in exception.errors():
        safe_error = dict(error)
        # Pydantic value errors may carry a ValueError object that JSONResponse
        # cannot encode; its message is already present in the safe `msg`.
        safe_error.pop("ctx", None)
        location = safe_error.get("loc", ())
        if any(str(part) in sensitive_fields for part in location):
            safe_error.pop("input", None)
        errors.append(safe_error)
    is_incident_request = request.url.path == "/incidents" or request.url.path.startswith(
        "/incidents/"
    )
    return JSONResponse(
        status_code=400 if is_incident_request else 422,
        content={"detail": errors},
    )


@app.exception_handler(Exception)
async def safe_unexpected_error(
    _request: Request,
    _exception: Exception,
) -> JSONResponse:
    """Return a stable JSON 500 without logging exception contents."""
    # Exception text/tracebacks can contain credentials, personal data,
    # or local storage paths. Log only a fixed diagnostic message.
    logger.error("Unhandled request failure; returning a safe server error")
    return JSONResponse(
        status_code=500,
        content={"detail": "An unexpected error occurred. Please try again."},
    )


app.add_middleware(
    CORSMiddleware,
    allow_origins=_frontend_origins(),
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(suppliers_router)
app.include_router(users_router)
app.include_router(auth_router)
app.include_router(profiles_router)
app.include_router(inventory_router)
app.include_router(incidents_router)
