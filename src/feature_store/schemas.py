from datetime import datetime
from decimal import Decimal
from typing import Any, Optional

from pydantic import BaseModel, ConfigDict


# ─── Auth ─────────────────────────────────────────────────────────────────────

class Token(BaseModel):
    access_token: str
    token_type: str


class TokenData(BaseModel):
    username: Optional[str] = None
    role: Optional[str] = None  # "admin" | "developer"


# ─── Feature ──────────────────────────────────────────────────────────────────

class FeatureBase(BaseModel):
    name: str
    description: Optional[str] = None
    product_id: int
    product_name: Optional[str] = None
    feature_type: str = "raw_device_api"   # "raw_device_api" | "extended"
    device_api_name: Optional[str] = None
    extended_url: Optional[str] = None
    tags: list[str] = []
    points_cost: Decimal = Decimal("0")
    is_published: bool = False


class FeatureCreate(FeatureBase):
    pass


class FeatureUpdate(BaseModel):
    name: Optional[str] = None
    description: Optional[str] = None
    feature_type: Optional[str] = None
    device_api_name: Optional[str] = None
    extended_url: Optional[str] = None
    tags: Optional[list[str]] = None
    points_cost: Optional[Decimal] = None
    is_published: Optional[bool] = None


class FeatureRead(FeatureBase):
    id: int
    created_by: Optional[str]
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)


# ─── Feature Developer ────────────────────────────────────────────────────────

class FeatureDeveloperBase(BaseModel):
    username: str
    assigned_product_ids: list[int] = []
    is_active: bool = True


class FeatureDeveloperCreate(FeatureDeveloperBase):
    password: str


class FeatureDeveloperUpdate(BaseModel):
    assigned_product_ids: Optional[list[int]] = None
    is_active: Optional[bool] = None
    password: Optional[str] = None


class FeatureDeveloperRead(FeatureDeveloperBase):
    id: int
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


# ─── User Points & Transactions ───────────────────────────────────────────────

class UserPointsRead(BaseModel):
    username: str
    balance: Decimal
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)


class PointsTopupRequest(BaseModel):
    username: str
    amount: Decimal
    description: Optional[str] = "Manual top-up"


class PointsTransactionRead(BaseModel):
    id: int
    username: str
    amount: Decimal
    transaction_type: str
    feature_id: Optional[int]
    description: Optional[str]
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


# ─── Feature Call ─────────────────────────────────────────────────────────────

class FeatureCallRequest(BaseModel):
    """
    Request body for calling a feature.

    When external auth is disabled (debug mode), the caller must supply
    username / product_id / device_id directly.
    When external auth is enabled, the auth service will return these values;
    the caller should still provide them so the request is self-describing.
    """
    username: str
    product_id: int
    device_id: str
    params: dict[str, Any] = {}


class FeatureCallResponse(BaseModel):
    feature_id: int
    feature_name: str
    status: str          # "success" | "error" | "timeout" | "insufficient_points"
    result: Optional[dict[str, Any]] = None
    points_deducted: Decimal = Decimal("0")
    remaining_balance: Optional[Decimal] = None
    error: Optional[str] = None


# ─── Feature Call Log ─────────────────────────────────────────────────────────

class FeatureCallLogRead(BaseModel):
    id: int
    feature_id: int
    username: str
    device_id: str
    product_id: int
    request_data: dict[str, Any]
    response_data: dict[str, Any]
    points_cost: Decimal
    success: bool
    error_message: Optional[str]
    called_at: datetime

    model_config = ConfigDict(from_attributes=True)
