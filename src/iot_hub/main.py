"""
IoT Hub – standalone FastAPI service.

Run with:
    uvicorn src.iot_hub.main:app --host 0.0.0.0 --port 8000 --reload
"""

import asyncio
import logging

from fastapi import Depends, FastAPI, HTTPException, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.security import OAuth2PasswordRequestForm
from sqlalchemy.orm import Session

from .auth import authenticate_user, create_access_token
from .config import settings
from .database import SessionLocal, engine, get_db
from .models import Base
from . import seed_data
from .mqtt_bridge import start_mqtt_bridge, stop_mqtt_bridge
from .routers import products, devices, users, external_api
from .schemas import Token

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

app = FastAPI(
    title="IoT Hub",
    description="Internal IoT Hub service for managing products, devices and APIs.",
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

    loop = asyncio.get_event_loop()
    start_mqtt_bridge(loop)
    logger.info("IoT Hub started.")


@app.on_event("shutdown")
async def on_shutdown():
    stop_mqtt_bridge()
    logger.info("IoT Hub stopped.")


# ─── Auth endpoint ────────────────────────────────────────────────────────────

@app.post("/auth/token", response_model=Token, tags=["auth"])
def login(
    form_data: OAuth2PasswordRequestForm = Depends(),
    db: Session = Depends(get_db),
):
    user = authenticate_user(db, form_data.username, form_data.password)
    if not user:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect username or password",
            headers={"WWW-Authenticate": "Bearer"},
        )
    token = create_access_token({"sub": user.username})
    return Token(access_token=token, token_type="bearer")


# ─── Include routers ──────────────────────────────────────────────────────────

app.include_router(products.router)
app.include_router(devices.router)
app.include_router(users.router)
app.include_router(external_api.router)


@app.get("/health", tags=["health"])
def health():
    return {"status": "ok", "service": "iot_hub"}
