"""
External-facing HTTP API for calling device APIs.

External systems (e.g. Feature Store) use these endpoints to:
- List available products and their APIs.
- Send an RPC call to a device and receive the response.
"""

import json
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from ..database import get_db
from ..models import Device, Product, ProductAPI, APIUsageLog
from ..schemas import ProductAPIRead, RPCCallRequest, RPCCallResponse

router = APIRouter(prefix="/external", tags=["external"])


@router.get("/products", response_model=list[dict])
def list_products_with_apis(db: Session = Depends(get_db)):
    """Return all products with their active API definitions (no auth required)."""
    products = db.query(Product).all()
    result = []
    for p in products:
        result.append(
            {
                "id": p.id,
                "name": p.name,
                "description": p.description,
                "tags": p.tags_list,
                "apis": [
                    {
                        "id": a.id,
                        "name": a.name,
                        "api_type": a.api_type,
                        "description": a.description,
                        "parameters_schema": a.parameters_schema_dict,
                        "response_schema": a.response_schema_dict,
                    }
                    for a in p.apis
                    if a.is_active
                ],
            }
        )
    return result


@router.post("/devices/{device_id}/rpc", response_model=RPCCallResponse)
async def call_device_rpc(
    device_id: str,
    payload: RPCCallRequest,
    called_by: str = Query(default="external", description="Identifier of the caller (e.g. username or service name)"),
    db: Session = Depends(get_db),
):
    """
    Send a JSON-RPC 2.0 call to a device via MQTT and return the response.
    This endpoint is intended for Feature Store (and other internal services).
    """
    from ..mqtt_bridge import send_rpc_call
    import uuid as _uuid

    device = db.query(Device).filter(Device.device_id == device_id).first()
    if not device:
        raise HTTPException(status_code=404, detail="Device not found.")
    if not device.is_online:
        raise HTTPException(status_code=503, detail="Device is currently offline.")

    request_id = str(_uuid.uuid4())
    log = APIUsageLog(
        device_id=device_id,
        api_name=payload.api_name,
        called_by=called_by,
        request_data=json.dumps(payload.params),
        status="pending",
    )
    db.add(log)
    db.commit()

    try:
        result = await send_rpc_call(
            product_id=str(device.product_id),
            device_id=device_id,
            api_name=payload.api_name,
            params=payload.params,
            timeout_seconds=payload.timeout_seconds,
        )
        log.status = "success"
        log.response_data = json.dumps(result)
        device.last_seen = datetime.now(timezone.utc)
        db.commit()
        return RPCCallResponse(request_id=request_id, status="success", result=result)
    except TimeoutError:
        log.status = "timeout"
        db.commit()
        return RPCCallResponse(
            request_id=request_id, status="timeout", error="Device did not respond in time."
        )
    except Exception as exc:
        log.status = "error"
        log.response_data = json.dumps({"error": str(exc)})
        db.commit()
        return RPCCallResponse(request_id=request_id, status="error", error=str(exc))
