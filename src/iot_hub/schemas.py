from datetime import datetime
from typing import Any, Optional

from pydantic import BaseModel, ConfigDict


# ─── Auth ────────────────────────────────────────────────────────────────────

class Token(BaseModel):
    access_token: str
    token_type: str


class TokenData(BaseModel):
    username: Optional[str] = None


# ─── User ────────────────────────────────────────────────────────────────────

class UserBase(BaseModel):
    username: str
    is_superadmin: bool = False
    allowed_tags: list[str] = []
    is_active: bool = True


class UserCreate(UserBase):
    password: str


class UserUpdate(BaseModel):
    is_active: Optional[bool] = None
    allowed_tags: Optional[list[str]] = None
    password: Optional[str] = None


class UserRead(UserBase):
    id: int
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


# ─── Product API ──────────────────────────────────────────────────────────────

class ProductAPIBase(BaseModel):
    name: str
    api_type: str  # "rpc" or "event"
    description: Optional[str] = None
    parameters_schema: dict[str, Any] = {}
    response_schema: dict[str, Any] = {}
    is_active: bool = True


class ProductAPICreate(ProductAPIBase):
    pass


class ProductAPIUpdate(BaseModel):
    name: Optional[str] = None
    api_type: Optional[str] = None
    description: Optional[str] = None
    parameters_schema: Optional[dict[str, Any]] = None
    response_schema: Optional[dict[str, Any]] = None
    is_active: Optional[bool] = None


class ProductAPIRead(ProductAPIBase):
    id: int
    product_id: int
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)


# ─── Product ──────────────────────────────────────────────────────────────────

class ProductBase(BaseModel):
    name: str
    description: Optional[str] = None
    tags: list[str] = []


class ProductCreate(ProductBase):
    pass


class ProductUpdate(BaseModel):
    name: Optional[str] = None
    description: Optional[str] = None
    tags: Optional[list[str]] = None


class ProductRead(ProductBase):
    id: int
    created_at: datetime
    updated_at: datetime
    apis: list[ProductAPIRead] = []

    model_config = ConfigDict(from_attributes=True)


class ProductReadBrief(ProductBase):
    id: int
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


# ─── Device ──────────────────────────────────────────────────────────────────

class DeviceBase(BaseModel):
    device_id: str
    product_id: int
    name: Optional[str] = None
    tags: list[str] = []


class DeviceCreate(DeviceBase):
    pass


class DeviceUpdate(BaseModel):
    name: Optional[str] = None
    tags: Optional[list[str]] = None
    is_online: Optional[bool] = None


class DeviceRead(DeviceBase):
    id: int
    is_online: bool
    last_seen: Optional[datetime]
    registered_at: datetime

    model_config = ConfigDict(from_attributes=True)


class DeviceRegisterRequest(BaseModel):
    device_id: str
    product_id: int
    name: Optional[str] = None


class DeviceRegisterResponse(BaseModel):
    device_id: str
    mqtt_broker: str
    mqtt_port: int
    mqtt_client_id: str
    mqtt_username: str
    mqtt_password: str
    topic_rpc_down: str    # subscribe for incoming RPC calls
    topic_rpc_up: str      # publish RPC responses
    topic_event_up: str    # publish device events


# ─── API Usage Log ────────────────────────────────────────────────────────────

class APIUsageLogRead(BaseModel):
    id: int
    device_id: str
    api_name: str
    called_by: Optional[str]
    request_data: dict[str, Any]
    response_data: dict[str, Any]
    status: str
    called_at: datetime

    model_config = ConfigDict(from_attributes=True)


# ─── Device Event ─────────────────────────────────────────────────────────────

class DeviceEventRead(BaseModel):
    id: int
    device_id: str
    event_name: str
    event_data: dict[str, Any]
    occurred_at: datetime

    model_config = ConfigDict(from_attributes=True)


# ─── RPC Call (online test tool) ─────────────────────────────────────────────

class RPCCallRequest(BaseModel):
    api_name: str
    params: dict[str, Any] = {}
    timeout_seconds: int = 30


class RPCCallResponse(BaseModel):
    request_id: str
    status: str          # "success" | "timeout" | "error"
    result: Optional[dict[str, Any]] = None
    error: Optional[str] = None
