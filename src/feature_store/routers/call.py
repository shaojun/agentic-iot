"""
Feature calling router.

External applications (web app / mobile app / agent) invoke features here.
Authentication is handled by the external auth service (or debug mode).
"""

import json
from decimal import Decimal
from typing import Any

import httpx
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from ..auth import FeatureUserContext, validate_feature_user
from ..database import get_db
from ..iot_hub_client import call_device_rpc
from ..models import Feature, FeatureCallLog, PointsTransaction, UserPoints
from ..schemas import FeatureCallRequest, FeatureCallResponse, FeatureCallLogRead

router = APIRouter(prefix="/call", tags=["call"])


@router.post("/{feature_id}", response_model=FeatureCallResponse)
async def call_feature(
    feature_id: int,
    payload: FeatureCallRequest,
    db: Session = Depends(get_db),
):
    """
    Call a published feature.

    The request body must contain username, product_id, and device_id.
    These are validated against the external auth service (or trusted directly
    when DISABLE_EXTERNAL_AUTH=true).
    """
    # 1. Validate feature user
    user_ctx: FeatureUserContext = await validate_feature_user(
        username=payload.username,
        product_id=payload.product_id,
        device_id=payload.device_id,
    )

    # 2. Fetch and validate the feature
    feature = db.query(Feature).filter(Feature.id == feature_id).first()
    if not feature:
        raise HTTPException(status_code=404, detail="Feature not found.")
    if not feature.is_published:
        raise HTTPException(status_code=403, detail="Feature is not published.")
    if feature.product_id != user_ctx.product_id:
        raise HTTPException(
            status_code=403,
            detail="Feature is not available for the product in your request.",
        )

    # 3. Check and deduct points
    points_cost = Decimal(str(feature.points_cost))
    balance = _get_or_create_balance(db, user_ctx.username)
    current_balance = Decimal(str(balance.balance))

    if points_cost > 0 and current_balance < points_cost:
        return FeatureCallResponse(
            feature_id=feature_id,
            feature_name=feature.name,
            status="insufficient_points",
            points_deducted=Decimal("0"),
            remaining_balance=current_balance,
            error="Insufficient points balance.",
        )

    # Deduct points
    if points_cost > 0:
        balance.balance = current_balance - points_cost
        tx = PointsTransaction(
            username=user_ctx.username,
            amount=-points_cost,
            transaction_type="deduction",
            feature_id=feature_id,
            description=f"Called feature '{feature.name}'",
        )
        db.add(tx)
        db.flush()

    remaining = Decimal(str(balance.balance))

    # 4. Execute the feature
    result, success, error_msg = await _execute_feature(
        feature=feature,
        device_id=user_ctx.device_id,
        params=payload.params,
        called_by=user_ctx.username,
    )

    # 5. Record the call log
    log = FeatureCallLog(
        feature_id=feature_id,
        username=user_ctx.username,
        device_id=user_ctx.device_id,
        product_id=user_ctx.product_id,
        request_data=json.dumps(payload.params),
        response_data=json.dumps(result or {}),
        points_cost=points_cost,
        success=success,
        error_message=error_msg,
    )
    db.add(log)
    db.commit()

    if success:
        response_status = "success"
    elif "timeout" in (error_msg or "").lower():
        response_status = "timeout"
    else:
        response_status = "error"
    return FeatureCallResponse(
        feature_id=feature_id,
        feature_name=feature.name,
        status=response_status,
        result=result,
        points_deducted=points_cost,
        remaining_balance=remaining,
        error=error_msg,
    )


@router.get("/logs/{username}", response_model=list[FeatureCallLogRead])
def get_call_logs_for_user(
    username: str,
    limit: int = 50,
    db: Session = Depends(get_db),
):
    """Retrieve call history for a specific username (no auth for now – add as needed)."""
    logs = (
        db.query(FeatureCallLog)
        .filter(FeatureCallLog.username == username)
        .order_by(FeatureCallLog.called_at.desc())
        .limit(limit)
        .all()
    )
    return [
        FeatureCallLogRead(
            id=lg.id,
            feature_id=lg.feature_id,
            username=lg.username,
            device_id=lg.device_id,
            product_id=lg.product_id,
            request_data=lg.request_data_dict,
            response_data=lg.response_data_dict,
            points_cost=lg.points_cost,
            success=lg.success,
            error_message=lg.error_message,
            called_at=lg.called_at,
        )
        for lg in logs
    ]


# ─── Helpers ─────────────────────────────────────────────────────────────────

def _get_or_create_balance(db: Session, username: str) -> UserPoints:
    up = db.query(UserPoints).filter(UserPoints.username == username).first()
    if not up:
        up = UserPoints(username=username, balance=Decimal("0"))
        db.add(up)
        db.flush()
    return up


async def _execute_feature(
    feature: Feature,
    device_id: str,
    params: dict[str, Any],
    called_by: str,
) -> tuple[dict | None, bool, str | None]:
    """
    Execute the feature and return (result, success, error_message).
    """
    if feature.feature_type == "raw_device_api":
        # Call IoT Hub external API
        try:
            response = await call_device_rpc(
                device_id=device_id,
                api_name=feature.device_api_name,
                params=params,
                called_by=called_by,
            )
            if response.get("status") == "success":
                return response.get("result"), True, None
            else:
                return None, False, response.get("error", "Device call failed.")
        except httpx.HTTPStatusError as exc:
            return None, False, f"IoT Hub error: {exc.response.status_code}"
        except Exception as exc:
            return None, False, str(exc)

    elif feature.feature_type == "extended":
        if not feature.extended_url:
            return None, False, "Extended feature URL is not configured."
        async with httpx.AsyncClient(timeout=30.0) as client:
            try:
                resp = await client.post(
                    feature.extended_url,
                    json={
                        "device_id": device_id,
                        "params": params,
                        "called_by": called_by,
                    },
                )
                resp.raise_for_status()
                return resp.json(), True, None
            except httpx.HTTPStatusError as exc:
                return None, False, f"Extended service error: {exc.response.status_code}"
            except Exception as exc:
                return None, False, str(exc)
    else:
        return None, False, f"Unknown feature type: {feature.feature_type}"
