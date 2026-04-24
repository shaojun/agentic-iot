import json
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from ..auth import get_current_active_user, require_superadmin
from ..config import settings
from ..database import get_db
from ..models import Device, DeviceEvent, APIUsageLog, Product, User
from ..schemas import (
    DeviceCreate,
    DeviceRead,
    DeviceRegisterRequest,
    DeviceRegisterResponse,
    DeviceUpdate,
    APIUsageLogRead,
    DeviceEventRead,
    RPCCallRequest,
    RPCCallResponse,
)

router = APIRouter(prefix="/devices", tags=["devices"])


# ─── Device registration (called by physical device) ─────────────────────────

@router.post("/register", response_model=DeviceRegisterResponse)
def register_device(
    payload: DeviceRegisterRequest,
    db: Session = Depends(get_db),
):
    """
    Called by a device when it comes online. Returns MQTT broker connection info.
    No authentication required (device registers itself with its device_id + product_id).
    """
    product = db.query(Product).filter(Product.id == payload.product_id).first()
    if not product:
        raise HTTPException(status_code=404, detail="Product not found.")

    device = db.query(Device).filter(Device.device_id == payload.device_id).first()
    if device:
        device.is_online = True
        device.last_seen = datetime.now(timezone.utc)
        if payload.name:
            device.name = payload.name
    else:
        device = Device(
            device_id=payload.device_id,
            product_id=payload.product_id,
            name=payload.name,
            is_online=True,
            last_seen=datetime.now(timezone.utc),
        )
        db.add(device)
    db.commit()

    return DeviceRegisterResponse(
        device_id=payload.device_id,
        mqtt_broker=settings.MQTT_BROKER,
        mqtt_port=settings.MQTT_PORT,
        mqtt_client_id=payload.device_id,
        mqtt_username=payload.device_id,
        mqtt_password=payload.device_id,
        topic_rpc_down=settings.TOPIC_RPC_DOWN.format(
            rpc_api_name="+",
            product_id=payload.product_id,
            device_id=payload.device_id,
        ),
        topic_rpc_up=settings.TOPIC_RPC_UP.format(
            rpc_api_name="+",
            product_id=payload.product_id,
            device_id=payload.device_id,
        ),
        topic_event_up=settings.TOPIC_EVENT_UP.format(
            event_api_name="+",
            product_id=payload.product_id,
            device_id=payload.device_id,
        ),
    )


# ─── Admin device CRUD ────────────────────────────────────────────────────────

@router.get("", response_model=list[DeviceRead])
def list_devices(
    tag: str = Query(None, description="Filter devices by tag"),
    product_id: int = Query(None, description="Filter devices by product"),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    q = db.query(Device)
    if product_id is not None:
        q = q.filter(Device.product_id == product_id)

    devices = q.all()
    devices = _filter_by_user_access(current_user, devices)

    if tag:
        devices = [d for d in devices if tag in d.tags_list]

    return [_device_to_read(d) for d in devices]


@router.post("", response_model=DeviceRead, status_code=status.HTTP_201_CREATED)
def create_device(
    payload: DeviceCreate,
    db: Session = Depends(get_db),
    _: User = Depends(require_superadmin),
):
    if db.query(Device).filter(Device.device_id == payload.device_id).first():
        raise HTTPException(status_code=400, detail="Device ID already registered.")
    product = db.query(Product).filter(Product.id == payload.product_id).first()
    if not product:
        raise HTTPException(status_code=404, detail="Product not found.")

    device = Device(
        device_id=payload.device_id,
        product_id=payload.product_id,
        name=payload.name,
        tags=json.dumps(payload.tags),
    )
    db.add(device)
    db.commit()
    db.refresh(device)
    return _device_to_read(device)


@router.get("/{device_id}", response_model=DeviceRead)
def get_device(
    device_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    device = _get_device_or_404(db, device_id)
    _check_device_access(current_user, device)
    return _device_to_read(device)


@router.put("/{device_id}", response_model=DeviceRead)
def update_device(
    device_id: str,
    payload: DeviceUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    device = _get_device_or_404(db, device_id)
    _check_device_access(current_user, device)
    if payload.name is not None:
        device.name = payload.name
    if payload.tags is not None:
        device.tags = json.dumps(payload.tags)
    if payload.is_online is not None:
        device.is_online = payload.is_online
    db.commit()
    db.refresh(device)
    return _device_to_read(device)


@router.delete("/{device_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_device(
    device_id: str,
    db: Session = Depends(get_db),
    _: User = Depends(require_superadmin),
):
    device = _get_device_or_404(db, device_id)
    db.delete(device)
    db.commit()


# ─── Bulk tag update ──────────────────────────────────────────────────────────

@router.post("/bulk-tag", response_model=list[DeviceRead])
def bulk_tag_devices(
    device_ids: list[str],
    tags: list[str],
    db: Session = Depends(get_db),
    _: User = Depends(require_superadmin),
):
    updated = []
    for did in device_ids:
        device = db.query(Device).filter(Device.device_id == did).first()
        if device:
            device.tags = json.dumps(tags)
            updated.append(device)
    db.commit()
    return [_device_to_read(d) for d in updated]


# ─── Device usage history ─────────────────────────────────────────────────────

@router.get("/{device_id}/usage", response_model=list[APIUsageLogRead])
def get_device_usage(
    device_id: str,
    limit: int = Query(50, ge=1, le=500),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    device = _get_device_or_404(db, device_id)
    _check_device_access(current_user, device)
    logs = (
        db.query(APIUsageLog)
        .filter(APIUsageLog.device_id == device_id)
        .order_by(APIUsageLog.called_at.desc())
        .limit(limit)
        .all()
    )
    return [_log_to_read(lg) for lg in logs]


# ─── Device events ────────────────────────────────────────────────────────────

@router.get("/{device_id}/events", response_model=list[DeviceEventRead])
def get_device_events(
    device_id: str,
    limit: int = Query(50, ge=1, le=500),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    device = _get_device_or_404(db, device_id)
    _check_device_access(current_user, device)
    events = (
        db.query(DeviceEvent)
        .filter(DeviceEvent.device_id == device_id)
        .order_by(DeviceEvent.occurred_at.desc())
        .limit(limit)
        .all()
    )
    return [
        DeviceEventRead(
            id=e.id,
            device_id=e.device_id,
            event_name=e.event_name,
            event_data=e.event_data_dict,
            occurred_at=e.occurred_at,
        )
        for e in events
    ]


# ─── Online test tool (send RPC call) ─────────────────────────────────────────

@router.post("/{device_id}/rpc", response_model=RPCCallResponse)
async def send_rpc_to_device(
    device_id: str,
    payload: RPCCallRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    """Admin online test tool: send a JSON-RPC call to a device and return its response."""
    from ..mqtt_bridge import send_rpc_call

    device = _get_device_or_404(db, device_id)
    _check_device_access(current_user, device)

    import uuid as _uuid
    request_id = str(_uuid.uuid4())

    log = APIUsageLog(
        device_id=device_id,
        api_name=payload.api_name,
        called_by=current_user.username,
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
        db.commit()
        return RPCCallResponse(request_id=request_id, status="success", result=result)
    except TimeoutError:
        log.status = "timeout"
        db.commit()
        return RPCCallResponse(request_id=request_id, status="timeout", error="Device did not respond in time.")
    except Exception as exc:
        log.status = "error"
        log.response_data = json.dumps({"error": str(exc)})
        db.commit()
        return RPCCallResponse(request_id=request_id, status="error", error=str(exc))


# ─── Helpers ─────────────────────────────────────────────────────────────────

def _get_device_or_404(db: Session, device_id: str) -> Device:
    device = db.query(Device).filter(Device.device_id == device_id).first()
    if not device:
        raise HTTPException(status_code=404, detail="Device not found.")
    return device


def _check_device_access(user: User, device: Device) -> None:
    if user.is_superadmin:
        return
    allowed = set(user.allowed_tags_list)
    if not allowed:
        raise HTTPException(status_code=403, detail="No tag-based access configured for this user.")
    device_tags = set(device.tags_list)
    if not allowed.intersection(device_tags):
        raise HTTPException(status_code=403, detail="Access to this device is not permitted.")


def _filter_by_user_access(user: User, devices: list[Device]) -> list[Device]:
    if user.is_superadmin:
        return devices
    allowed = set(user.allowed_tags_list)
    if not allowed:
        return []
    return [d for d in devices if allowed.intersection(set(d.tags_list))]


def _device_to_read(device: Device) -> DeviceRead:
    return DeviceRead(
        id=device.id,
        device_id=device.device_id,
        product_id=device.product_id,
        name=device.name,
        tags=device.tags_list,
        is_online=device.is_online,
        last_seen=device.last_seen,
        registered_at=device.registered_at,
    )


def _log_to_read(lg: APIUsageLog) -> APIUsageLogRead:
    return APIUsageLogRead(
        id=lg.id,
        device_id=lg.device_id,
        api_name=lg.api_name,
        called_by=lg.called_by,
        request_data=lg.request_data_dict,
        response_data=lg.response_data_dict,
        status=lg.status,
        called_at=lg.called_at,
    )
