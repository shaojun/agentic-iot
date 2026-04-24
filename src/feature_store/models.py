import json
from datetime import datetime, timezone

from sqlalchemy import Boolean, Column, DateTime, ForeignKey, Integer, Numeric, String, Text
from sqlalchemy.orm import relationship

from .database import Base


def utcnow():
    return datetime.now(timezone.utc)


class Feature(Base):
    """A published capability exposed to external applications."""

    __tablename__ = "features"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(255), nullable=False, index=True)
    description = Column(Text, nullable=True)
    product_id = Column(Integer, nullable=False, index=True)  # refers to IoT Hub product id
    product_name = Column(String(255), nullable=True)         # denormalised for display

    # "raw_device_api" – directly maps to a Device API
    # "extended"       – custom endpoint URL
    feature_type = Column(String(50), nullable=False, default="raw_device_api")
    device_api_name = Column(String(255), nullable=True)   # for raw_device_api
    extended_url = Column(String(1024), nullable=True)     # for extended features

    tags = Column(Text, default="[]")           # JSON list
    points_cost = Column(Numeric(10, 2), default=0)
    is_published = Column(Boolean, default=False)
    created_by = Column(String(255), nullable=True)
    created_at = Column(DateTime, default=utcnow)
    updated_at = Column(DateTime, default=utcnow, onupdate=utcnow)

    call_logs = relationship("FeatureCallLog", back_populates="feature", cascade="all, delete-orphan")

    @property
    def tags_list(self) -> list:
        return json.loads(self.tags or "[]")

    @tags_list.setter
    def tags_list(self, value: list):
        self.tags = json.dumps(value)


class FeatureDeveloper(Base):
    """Third-party developers who can create/manage features for assigned products."""

    __tablename__ = "feature_developers"

    id = Column(Integer, primary_key=True, index=True)
    username = Column(String(255), unique=True, nullable=False, index=True)
    hashed_password = Column(String(255), nullable=False)
    assigned_product_ids = Column(Text, default="[]")  # JSON list of product IDs (ints)
    is_active = Column(Boolean, default=True)
    created_at = Column(DateTime, default=utcnow)

    @property
    def assigned_product_ids_list(self) -> list[int]:
        return json.loads(self.assigned_product_ids or "[]")

    @assigned_product_ids_list.setter
    def assigned_product_ids_list(self, value: list[int]):
        self.assigned_product_ids = json.dumps(value)


class FeatureCallLog(Base):
    """Audit log for every feature invocation."""

    __tablename__ = "feature_call_logs"

    id = Column(Integer, primary_key=True, index=True)
    feature_id = Column(Integer, ForeignKey("features.id"), nullable=False, index=True)
    username = Column(String(255), nullable=False)
    device_id = Column(String(255), nullable=False)
    product_id = Column(Integer, nullable=False)
    request_data = Column(Text, default="{}")
    response_data = Column(Text, default="{}")
    points_cost = Column(Numeric(10, 2), default=0)
    success = Column(Boolean, default=False)
    error_message = Column(Text, nullable=True)
    called_at = Column(DateTime, default=utcnow)

    feature = relationship("Feature", back_populates="call_logs")

    @property
    def request_data_dict(self) -> dict:
        return json.loads(self.request_data or "{}")

    @property
    def response_data_dict(self) -> dict:
        return json.loads(self.response_data or "{}")


class UserPoints(Base):
    """Points balance for feature users (identified by username)."""

    __tablename__ = "user_points"

    id = Column(Integer, primary_key=True, index=True)
    username = Column(String(255), unique=True, nullable=False, index=True)
    balance = Column(Numeric(10, 2), default=0)
    updated_at = Column(DateTime, default=utcnow, onupdate=utcnow)


class PointsTransaction(Base):
    """Ledger of all points changes."""

    __tablename__ = "points_transactions"

    id = Column(Integer, primary_key=True, index=True)
    username = Column(String(255), nullable=False, index=True)
    amount = Column(Numeric(10, 2), nullable=False)        # positive = credit, negative = debit
    transaction_type = Column(String(50), nullable=False)  # "purchase" | "deduction" | "refund"
    feature_id = Column(Integer, nullable=True)
    description = Column(Text, nullable=True)
    created_at = Column(DateTime, default=utcnow)


class AdminUser(Base):
    """Super-admin user for the Feature Store."""

    __tablename__ = "admin_users"

    id = Column(Integer, primary_key=True, index=True)
    username = Column(String(255), unique=True, nullable=False, index=True)
    hashed_password = Column(String(255), nullable=False)
    is_active = Column(Boolean, default=True)
    created_at = Column(DateTime, default=utcnow)
