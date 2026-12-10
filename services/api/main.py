"""FastAPI application for the Brasaland Supplier Directory."""

from contextlib import asynccontextmanager
import os

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from dotenv import load_dotenv

from routes.suppliers import router as suppliers_router
from routes.auth import router as auth_router
from routes.profiles import router as profiles_router
from routes.users import router as users_router
from seed import seed_suppliers


load_dotenv()


def _frontend_origins() -> list[str]:
    """Read comma-separated development origins from the environment."""
    configured_origins = os.getenv(
        "FRONTEND_ORIGINS",
        "http://localhost:3000,http://localhost:5173",
    )
    return [origin.strip() for origin in configured_origins.split(",") if origin.strip()]


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Seed initial suppliers when the API starts."""
    seed_suppliers()
    yield


app = FastAPI(
    title="Brasaland Supplier Directory API",
    description="Lightweight API for managing Brasaland suppliers.",
    lifespan=lifespan,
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
