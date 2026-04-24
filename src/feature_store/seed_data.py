"""
Seed data for Feature Store.

Creates the superadmin user and (optionally) syncs Device APIs from IoT Hub as features.
Sync from IoT Hub happens at runtime via the /features/sync endpoint.
"""

from sqlalchemy.orm import Session

from .auth import hash_password
from .config import settings
from .models import AdminUser


def seed_superadmin(db: Session) -> None:
    existing = db.query(AdminUser).filter(AdminUser.username == settings.SUPERADMIN_USERNAME).first()
    if existing:
        return
    admin = AdminUser(
        username=settings.SUPERADMIN_USERNAME,
        hashed_password=hash_password(settings.SUPERADMIN_PASSWORD),
        is_active=True,
    )
    db.add(admin)
    db.commit()


def run_all(db: Session) -> None:
    seed_superadmin(db)
