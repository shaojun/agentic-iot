"""
Feature Developer management router (admin only).
"""

import json

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from ..auth import get_current_admin, hash_password
from ..database import get_db
from ..models import AdminUser, FeatureDeveloper
from ..schemas import FeatureDeveloperCreate, FeatureDeveloperRead, FeatureDeveloperUpdate

router = APIRouter(prefix="/developers", tags=["developers"])


@router.get("", response_model=list[FeatureDeveloperRead])
def list_developers(
    db: Session = Depends(get_db),
    _: AdminUser = Depends(get_current_admin),
):
    return [_dev_to_read(d) for d in db.query(FeatureDeveloper).all()]


@router.post("", response_model=FeatureDeveloperRead, status_code=status.HTTP_201_CREATED)
def create_developer(
    payload: FeatureDeveloperCreate,
    db: Session = Depends(get_db),
    _: AdminUser = Depends(get_current_admin),
):
    if db.query(FeatureDeveloper).filter(FeatureDeveloper.username == payload.username).first():
        raise HTTPException(status_code=400, detail="Username already exists.")
    dev = FeatureDeveloper(
        username=payload.username,
        hashed_password=hash_password(payload.password),
        assigned_product_ids=json.dumps(payload.assigned_product_ids),
        is_active=payload.is_active,
    )
    db.add(dev)
    db.commit()
    db.refresh(dev)
    return _dev_to_read(dev)


@router.get("/{username}", response_model=FeatureDeveloperRead)
def get_developer(
    username: str,
    db: Session = Depends(get_db),
    _: AdminUser = Depends(get_current_admin),
):
    dev = db.query(FeatureDeveloper).filter(FeatureDeveloper.username == username).first()
    if not dev:
        raise HTTPException(status_code=404, detail="Developer not found.")
    return _dev_to_read(dev)


@router.put("/{username}", response_model=FeatureDeveloperRead)
def update_developer(
    username: str,
    payload: FeatureDeveloperUpdate,
    db: Session = Depends(get_db),
    _: AdminUser = Depends(get_current_admin),
):
    dev = db.query(FeatureDeveloper).filter(FeatureDeveloper.username == username).first()
    if not dev:
        raise HTTPException(status_code=404, detail="Developer not found.")
    if payload.assigned_product_ids is not None:
        dev.assigned_product_ids = json.dumps(payload.assigned_product_ids)
    if payload.is_active is not None:
        dev.is_active = payload.is_active
    if payload.password is not None:
        dev.hashed_password = hash_password(payload.password)
    db.commit()
    db.refresh(dev)
    return _dev_to_read(dev)


@router.delete("/{username}", status_code=status.HTTP_204_NO_CONTENT)
def delete_developer(
    username: str,
    db: Session = Depends(get_db),
    _: AdminUser = Depends(get_current_admin),
):
    dev = db.query(FeatureDeveloper).filter(FeatureDeveloper.username == username).first()
    if not dev:
        raise HTTPException(status_code=404, detail="Developer not found.")
    db.delete(dev)
    db.commit()


# ─── Helpers ─────────────────────────────────────────────────────────────────

def _dev_to_read(dev: FeatureDeveloper) -> FeatureDeveloperRead:
    return FeatureDeveloperRead(
        id=dev.id,
        username=dev.username,
        assigned_product_ids=dev.assigned_product_ids_list,
        is_active=dev.is_active,
        created_at=dev.created_at,
    )
