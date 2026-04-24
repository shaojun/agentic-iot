"""
Feature management router.

Admins can fully manage features.
Developers can manage features for products they are assigned to.
"""

import json
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from ..auth import get_admin_or_developer, get_current_admin
from ..database import get_db
from ..iot_hub_client import get_products_with_apis
from ..models import AdminUser, Feature, FeatureDeveloper
from ..schemas import FeatureCreate, FeatureRead, FeatureUpdate

router = APIRouter(prefix="/features", tags=["features"])


# ─── List / Get ───────────────────────────────────────────────────────────────

@router.get("", response_model=list[FeatureRead])
def list_features(
    product_id: Optional[int] = Query(None),
    published_only: bool = Query(False),
    tag: Optional[str] = Query(None),
    db: Session = Depends(get_db),
):
    """Public listing – no auth required (internal/external can call this)."""
    q = db.query(Feature)
    if product_id is not None:
        q = q.filter(Feature.product_id == product_id)
    if published_only:
        q = q.filter(Feature.is_published == True)  # noqa: E712 – SQLAlchemy requires == not `is`
    features = q.all()
    if tag:
        features = [f for f in features if tag in f.tags_list]
    return [_feature_to_read(f) for f in features]


@router.get("/{feature_id}", response_model=FeatureRead)
def get_feature(feature_id: int, db: Session = Depends(get_db)):
    return _feature_to_read(_get_or_404(db, feature_id))


# ─── Create / Update / Delete ─────────────────────────────────────────────────

@router.post("", response_model=FeatureRead, status_code=status.HTTP_201_CREATED)
def create_feature(
    payload: FeatureCreate,
    db: Session = Depends(get_db),
    auth=Depends(get_admin_or_developer),
):
    role, user = auth
    _check_product_access(role, user, payload.product_id)

    feature = Feature(
        name=payload.name,
        description=payload.description,
        product_id=payload.product_id,
        product_name=payload.product_name,
        feature_type=payload.feature_type,
        device_api_name=payload.device_api_name,
        extended_url=payload.extended_url,
        tags=json.dumps(payload.tags),
        points_cost=payload.points_cost,
        is_published=payload.is_published,
        created_by=user.username if user else "admin",
    )
    db.add(feature)
    db.commit()
    db.refresh(feature)
    return _feature_to_read(feature)


@router.put("/{feature_id}", response_model=FeatureRead)
def update_feature(
    feature_id: int,
    payload: FeatureUpdate,
    db: Session = Depends(get_db),
    auth=Depends(get_admin_or_developer),
):
    role, user = auth
    feature = _get_or_404(db, feature_id)
    _check_product_access(role, user, feature.product_id)

    if payload.name is not None:
        feature.name = payload.name
    if payload.description is not None:
        feature.description = payload.description
    if payload.feature_type is not None:
        feature.feature_type = payload.feature_type
    if payload.device_api_name is not None:
        feature.device_api_name = payload.device_api_name
    if payload.extended_url is not None:
        feature.extended_url = payload.extended_url
    if payload.tags is not None:
        feature.tags = json.dumps(payload.tags)
    if payload.points_cost is not None:
        feature.points_cost = payload.points_cost
    if payload.is_published is not None:
        feature.is_published = payload.is_published
    db.commit()
    db.refresh(feature)
    return _feature_to_read(feature)


@router.delete("/{feature_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_feature(
    feature_id: int,
    db: Session = Depends(get_db),
    auth=Depends(get_admin_or_developer),
):
    role, user = auth
    feature = _get_or_404(db, feature_id)
    _check_product_access(role, user, feature.product_id)
    db.delete(feature)
    db.commit()


# ─── Sync from IoT Hub ────────────────────────────────────────────────────────

@router.post("/sync", tags=["features"])
async def sync_features_from_iot_hub(
    db: Session = Depends(get_db),
    _: AdminUser = Depends(get_current_admin),
):
    """
    Pull all active Device APIs from IoT Hub and expose them as features in the store.
    Existing features with the same product_id + device_api_name are not duplicated.
    """
    try:
        products = await get_products_with_apis()
    except Exception as exc:
        raise HTTPException(
            status_code=502,
            detail=f"Could not reach IoT Hub: {exc}",
        ) from exc

    created = 0
    for product in products:
        for api in product.get("apis", []):
            if api.get("api_type") != "rpc":
                continue  # only expose rpc apis as callable features
            existing = (
                db.query(Feature)
                .filter(
                    Feature.product_id == product["id"],
                    Feature.device_api_name == api["name"],
                    Feature.feature_type == "raw_device_api",
                )
                .first()
            )
            if existing:
                continue
            feature = Feature(
                name=api["name"],
                description=api.get("description"),
                product_id=product["id"],
                product_name=product.get("name"),
                feature_type="raw_device_api",
                device_api_name=api["name"],
                tags=json.dumps(product.get("tags", [])),
                points_cost=0,
                is_published=True,
                created_by="system",
            )
            db.add(feature)
            created += 1
    db.commit()
    return {"synced": created, "message": f"Created {created} new feature(s) from IoT Hub."}


# ─── Helpers ─────────────────────────────────────────────────────────────────

def _get_or_404(db: Session, feature_id: int) -> Feature:
    f = db.query(Feature).filter(Feature.id == feature_id).first()
    if not f:
        raise HTTPException(status_code=404, detail="Feature not found.")
    return f


def _check_product_access(role: str, user, product_id: int) -> None:
    if role == "admin":
        return  # admins can manage any feature
    # developer role
    if user is None:
        return
    if product_id not in user.assigned_product_ids_list:
        raise HTTPException(
            status_code=403,
            detail="You are not assigned to manage features for this product.",
        )


def _feature_to_read(f: Feature) -> FeatureRead:
    return FeatureRead(
        id=f.id,
        name=f.name,
        description=f.description,
        product_id=f.product_id,
        product_name=f.product_name,
        feature_type=f.feature_type,
        device_api_name=f.device_api_name,
        extended_url=f.extended_url,
        tags=f.tags_list,
        points_cost=f.points_cost,
        is_published=f.is_published,
        created_by=f.created_by,
        created_at=f.created_at,
        updated_at=f.updated_at,
    )
