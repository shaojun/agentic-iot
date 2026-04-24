"""
Feature Store – standalone FastAPI service.

Run with:
    uvicorn src.feature_store.main:app --host 0.0.0.0 --port 8001 --reload
"""

import logging

from fastapi import Depends, FastAPI, HTTPException, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.security import OAuth2PasswordRequestForm
from sqlalchemy.orm import Session

from .auth import (
    authenticate_admin,
    authenticate_developer,
    create_access_token,
)
from .config import settings
from .database import SessionLocal, engine, get_db
from .models import Base
from . import seed_data
from .routers import features, developers, billing, call
from .schemas import Token

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

app = FastAPI(
    title="Feature Store",
    description=(
        "Feature Store service – exposes Device APIs and extended features "
        "to external applications with user access control and points billing."
    ),
    version="1.0.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.on_event("startup")
async def on_startup():
    Base.metadata.create_all(bind=engine)
    db = SessionLocal()
    try:
        seed_data.run_all(db)
    finally:
        db.close()
    logger.info(
        "Feature Store started. External auth: %s",
        "DISABLED (debug)" if settings.DISABLE_EXTERNAL_AUTH else "ENABLED",
    )


# ─── Auth endpoint ────────────────────────────────────────────────────────────

@app.post("/auth/token", response_model=Token, tags=["auth"])
def login(
    form_data: OAuth2PasswordRequestForm = Depends(),
    db: Session = Depends(get_db),
):
    """
    Obtain a JWT for either an admin or a developer account.
    The returned token encodes the role ('admin' or 'developer').
    """
    # Try admin first
    admin = authenticate_admin(db, form_data.username, form_data.password)
    if admin:
        token = create_access_token({"sub": admin.username, "role": "admin"})
        return Token(access_token=token, token_type="bearer")

    # Try developer
    dev = authenticate_developer(db, form_data.username, form_data.password)
    if dev:
        token = create_access_token({"sub": dev.username, "role": "developer"})
        return Token(access_token=token, token_type="bearer")

    raise HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Incorrect username or password",
        headers={"WWW-Authenticate": "Bearer"},
    )


# ─── Include routers ──────────────────────────────────────────────────────────

app.include_router(features.router)
app.include_router(developers.router)
app.include_router(billing.router)
app.include_router(call.router)


@app.get("/health", tags=["health"])
def health():
    return {
        "status": "ok",
        "service": "feature_store",
        "external_auth_enabled": not settings.DISABLE_EXTERNAL_AUTH,
    }
