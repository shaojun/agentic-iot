"""
Billing / points management router (admin only).
"""

from decimal import Decimal

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from ..auth import get_current_admin
from ..database import get_db
from ..models import AdminUser, PointsTransaction, UserPoints
from ..schemas import PointsTopupRequest, PointsTransactionRead, UserPointsRead

router = APIRouter(prefix="/billing", tags=["billing"])


def _get_or_create_balance(db: Session, username: str) -> UserPoints:
    up = db.query(UserPoints).filter(UserPoints.username == username).first()
    if not up:
        up = UserPoints(username=username, balance=Decimal("0"))
        db.add(up)
        db.flush()
    return up


@router.get("/balance/{username}", response_model=UserPointsRead)
def get_balance(
    username: str,
    db: Session = Depends(get_db),
    _: AdminUser = Depends(get_current_admin),
):
    balance = _get_or_create_balance(db, username)
    db.commit()
    return UserPointsRead(
        username=balance.username,
        balance=balance.balance,
        updated_at=balance.updated_at,
    )


@router.post("/topup", response_model=UserPointsRead)
def topup_points(
    payload: PointsTopupRequest,
    db: Session = Depends(get_db),
    _: AdminUser = Depends(get_current_admin),
):
    if payload.amount <= 0:
        raise HTTPException(status_code=400, detail="Top-up amount must be positive.")
    balance = _get_or_create_balance(db, payload.username)
    balance.balance = Decimal(str(balance.balance)) + payload.amount

    tx = PointsTransaction(
        username=payload.username,
        amount=payload.amount,
        transaction_type="purchase",
        description=payload.description,
    )
    db.add(tx)
    db.commit()
    db.refresh(balance)
    return UserPointsRead(
        username=balance.username,
        balance=balance.balance,
        updated_at=balance.updated_at,
    )


@router.get("/transactions/{username}", response_model=list[PointsTransactionRead])
def list_transactions(
    username: str,
    limit: int = Query(50, ge=1, le=500),
    db: Session = Depends(get_db),
    _: AdminUser = Depends(get_current_admin),
):
    txns = (
        db.query(PointsTransaction)
        .filter(PointsTransaction.username == username)
        .order_by(PointsTransaction.created_at.desc())
        .limit(limit)
        .all()
    )
    return [
        PointsTransactionRead(
            id=t.id,
            username=t.username,
            amount=t.amount,
            transaction_type=t.transaction_type,
            feature_id=t.feature_id,
            description=t.description,
            created_at=t.created_at,
        )
        for t in txns
    ]
