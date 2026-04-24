"""
Authentication and authorisation for the Feature Store.

Roles:
- admin        – JWT-authenticated superadmin (AdminUser table)
- developer    – JWT-authenticated feature developer (FeatureDeveloper table)
- feature_user – external caller validated via external auth service (or debug mode)
"""

from datetime import datetime, timedelta, timezone
from typing import Optional, Union

import bcrypt
import httpx
from jose import JWTError, jwt
from fastapi import Depends, HTTPException, status
from fastapi.security import OAuth2PasswordBearer
from sqlalchemy.orm import Session

from .config import settings
from .database import get_db
from .models import AdminUser, FeatureDeveloper

oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/auth/token")


def hash_password(password: str) -> str:
    return bcrypt.hashpw(password.encode(), bcrypt.gensalt()).decode()


def verify_password(plain: str, hashed: str) -> bool:
    return bcrypt.checkpw(plain.encode(), hashed.encode())


def create_access_token(data: dict, expires_delta: Optional[timedelta] = None) -> str:
    to_encode = data.copy()
    expire = datetime.now(timezone.utc) + (
        expires_delta or timedelta(minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES)
    )
    to_encode.update({"exp": expire})
    return jwt.encode(to_encode, settings.SECRET_KEY, algorithm=settings.ALGORITHM)


# ─── Admin auth ───────────────────────────────────────────────────────────────

def authenticate_admin(db: Session, username: str, password: str) -> Optional[AdminUser]:
    user = db.query(AdminUser).filter(AdminUser.username == username).first()
    if not user or not verify_password(password, user.hashed_password):
        return None
    return user


def authenticate_developer(db: Session, username: str, password: str) -> Optional[FeatureDeveloper]:
    dev = db.query(FeatureDeveloper).filter(FeatureDeveloper.username == username).first()
    if not dev or not verify_password(password, dev.hashed_password):
        return None
    return dev


def _decode_token(token: str) -> dict:
    credentials_exc = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Could not validate credentials",
        headers={"WWW-Authenticate": "Bearer"},
    )
    try:
        payload = jwt.decode(token, settings.SECRET_KEY, algorithms=[settings.ALGORITHM])
        return payload
    except JWTError:
        raise credentials_exc


def get_current_admin(
    token: str = Depends(oauth2_scheme),
    db: Session = Depends(get_db),
) -> AdminUser:
    payload = _decode_token(token)
    username: str = payload.get("sub")
    role: str = payload.get("role", "")
    if not username or role != "admin":
        raise HTTPException(status_code=403, detail="Admin access required.")
    user = db.query(AdminUser).filter(AdminUser.username == username).first()
    if not user or not user.is_active:
        raise HTTPException(status_code=401, detail="Admin user not found or inactive.")
    return user


def get_admin_or_developer(
    token: str = Depends(oauth2_scheme),
    db: Session = Depends(get_db),
) -> tuple[str, Union[AdminUser, FeatureDeveloper]]:
    """Returns (role, user_object) where role is 'admin' or 'developer'."""
    payload = _decode_token(token)
    username: str = payload.get("sub")
    role: str = payload.get("role", "")
    if role == "admin":
        user = db.query(AdminUser).filter(AdminUser.username == username).first()
        if not user or not user.is_active:
            raise HTTPException(status_code=401, detail="Admin not found or inactive.")
        return ("admin", user)
    elif role == "developer":
        dev = db.query(FeatureDeveloper).filter(FeatureDeveloper.username == username).first()
        if not dev or not dev.is_active:
            raise HTTPException(status_code=401, detail="Developer not found or inactive.")
        return ("developer", dev)
    raise HTTPException(status_code=403, detail="Insufficient privileges.")


# ─── External auth for feature users ─────────────────────────────────────────

class FeatureUserContext:
    """Validated context about the feature user making a request."""

    def __init__(self, username: str, product_id: int, device_id: str):
        self.username = username
        self.product_id = product_id
        self.device_id = device_id


async def validate_feature_user(
    username: str,
    product_id: int,
    device_id: str,
) -> FeatureUserContext:
    """
    Validate a feature user request.

    1. If DISABLE_EXTERNAL_AUTH is True, trust the supplied credentials directly.
    2. Otherwise, call the configured EXTERNAL_AUTH_URL.
       The external service receives:
         POST body: { "username": "...", "product_id": ..., "device_id": "..." }
       Expected response:
         { "valid": true/false, "username": "...", "product_id": ..., "device_id": "..." }
    """
    if settings.DISABLE_EXTERNAL_AUTH:
        return FeatureUserContext(
            username=username,
            product_id=product_id,
            device_id=device_id,
        )

    if not settings.EXTERNAL_AUTH_URL:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=(
                "External auth service URL is not configured. "
                "Set EXTERNAL_AUTH_URL or enable DISABLE_EXTERNAL_AUTH for debug mode."
            ),
        )

    async with httpx.AsyncClient(timeout=10.0) as client:
        try:
            resp = await client.post(
                settings.EXTERNAL_AUTH_URL,
                json={
                    "username": username,
                    "product_id": product_id,
                    "device_id": device_id,
                },
            )
            resp.raise_for_status()
            data = resp.json()
        except httpx.HTTPStatusError as exc:
            raise HTTPException(
                status_code=status.HTTP_502_BAD_GATEWAY,
                detail=f"External auth service returned error: {exc.response.status_code}",
            ) from exc
        except Exception as exc:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail=f"External auth service unreachable: {exc}",
            ) from exc

    if not data.get("valid", False):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Access denied by external auth service.",
        )

    return FeatureUserContext(
        username=data.get("username", username),
        product_id=int(data.get("product_id", product_id)),
        device_id=str(data.get("device_id", device_id)),
    )
