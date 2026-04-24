import json
from datetime import datetime, timezone

from sqlalchemy import Boolean, Column, DateTime, ForeignKey, Integer, String, Text
from sqlalchemy.orm import relationship

from .database import Base


def utcnow():
    return datetime.now(timezone.utc)


class Product(Base):
    __tablename__ = "products"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(255), unique=True, nullable=False, index=True)
    description = Column(Text, nullable=True)
    tags = Column(Text, default="[]")  # JSON list of tag strings
    created_at = Column(DateTime, default=utcnow)
    updated_at = Column(DateTime, default=utcnow, onupdate=utcnow)

    apis = relationship("ProductAPI", back_populates="product", cascade="all, delete-orphan")
    devices = relationship("Device", back_populates="product")

    @property
    def tags_list(self) -> list:
        return json.loads(self.tags or "[]")

    @tags_list.setter
    def tags_list(self, value: list):
        self.tags = json.dumps(value)


class ProductAPI(Base):
    __tablename__ = "product_apis"

    id = Column(Integer, primary_key=True, index=True)
    product_id = Column(Integer, ForeignKey("products.id"), nullable=False)
    name = Column(String(255), nullable=False, index=True)
    api_type = Column(String(20), nullable=False)  # "rpc" or "event"
    description = Column(Text, nullable=True)
    parameters_schema = Column(Text, default="{}")   # JSON schema
    response_schema = Column(Text, default="{}")     # JSON schema
    is_active = Column(Boolean, default=True)
    created_at = Column(DateTime, default=utcnow)
    updated_at = Column(DateTime, default=utcnow, onupdate=utcnow)

    product = relationship("Product", back_populates="apis")

    @property
    def parameters_schema_dict(self) -> dict:
        return json.loads(self.parameters_schema or "{}")

    @parameters_schema_dict.setter
    def parameters_schema_dict(self, value: dict):
        self.parameters_schema = json.dumps(value)

    @property
    def response_schema_dict(self) -> dict:
        return json.loads(self.response_schema or "{}")

    @response_schema_dict.setter
    def response_schema_dict(self, value: dict):
        self.response_schema = json.dumps(value)


class Device(Base):
    __tablename__ = "devices"

    id = Column(Integer, primary_key=True, index=True)
    device_id = Column(String(255), unique=True, nullable=False, index=True)
    product_id = Column(Integer, ForeignKey("products.id"), nullable=False)
    name = Column(String(255), nullable=True)
    tags = Column(Text, default="[]")  # JSON list of tag strings
    is_online = Column(Boolean, default=False)
    last_seen = Column(DateTime, nullable=True)
    registered_at = Column(DateTime, default=utcnow)

    product = relationship("Product", back_populates="devices")
    usage_logs = relationship("APIUsageLog", back_populates="device", cascade="all, delete-orphan")
    events = relationship("DeviceEvent", back_populates="device", cascade="all, delete-orphan")

    @property
    def tags_list(self) -> list:
        return json.loads(self.tags or "[]")

    @tags_list.setter
    def tags_list(self, value: list):
        self.tags = json.dumps(value)


class DeviceEvent(Base):
    __tablename__ = "device_events"

    id = Column(Integer, primary_key=True, index=True)
    device_id = Column(String(255), ForeignKey("devices.device_id"), nullable=False)
    event_name = Column(String(255), nullable=False)
    event_data = Column(Text, default="{}")  # JSON payload
    occurred_at = Column(DateTime, default=utcnow)

    device = relationship("Device", back_populates="events")

    @property
    def event_data_dict(self) -> dict:
        return json.loads(self.event_data or "{}")


class APIUsageLog(Base):
    __tablename__ = "api_usage_logs"

    id = Column(Integer, primary_key=True, index=True)
    device_id = Column(String(255), ForeignKey("devices.device_id"), nullable=False)
    api_name = Column(String(255), nullable=False)
    called_by = Column(String(255), nullable=True)  # username or external caller
    request_data = Column(Text, default="{}")   # JSON
    response_data = Column(Text, default="{}")  # JSON
    status = Column(String(50), default="pending")  # pending / success / timeout / error
    called_at = Column(DateTime, default=utcnow)

    device = relationship("Device", back_populates="usage_logs")

    @property
    def request_data_dict(self) -> dict:
        return json.loads(self.request_data or "{}")

    @property
    def response_data_dict(self) -> dict:
        return json.loads(self.response_data or "{}")


class User(Base):
    __tablename__ = "users"

    id = Column(Integer, primary_key=True, index=True)
    username = Column(String(255), unique=True, nullable=False, index=True)
    hashed_password = Column(String(255), nullable=False)
    is_superadmin = Column(Boolean, default=False)
    allowed_tags = Column(Text, default="[]")  # JSON list; empty means no restriction for superadmin
    is_active = Column(Boolean, default=True)
    created_at = Column(DateTime, default=utcnow)

    @property
    def allowed_tags_list(self) -> list:
        return json.loads(self.allowed_tags or "[]")

    @allowed_tags_list.setter
    def allowed_tags_list(self, value: list):
        self.allowed_tags = json.dumps(value)
