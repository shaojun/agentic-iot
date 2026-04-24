import json

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from ..auth import require_superadmin, get_current_active_user, hash_password
from ..database import get_db
from ..models import User
from ..schemas import UserCreate, UserRead, UserUpdate

router = APIRouter(prefix="/users", tags=["users"])


@router.get("", response_model=list[UserRead])
def list_users(
    db: Session = Depends(get_db),
    _: User = Depends(require_superadmin),
):
    return [_user_to_read(u) for u in db.query(User).all()]


@router.post("", response_model=UserRead, status_code=status.HTTP_201_CREATED)
def create_user(
    payload: UserCreate,
    db: Session = Depends(get_db),
    _: User = Depends(require_superadmin),
):
    if db.query(User).filter(User.username == payload.username).first():
        raise HTTPException(status_code=400, detail="Username already exists.")
    user = User(
        username=payload.username,
        hashed_password=hash_password(payload.password),
        is_superadmin=payload.is_superadmin,
        allowed_tags=json.dumps(payload.allowed_tags),
        is_active=payload.is_active,
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    return _user_to_read(user)


@router.get("/{username}", response_model=UserRead)
def get_user(
    username: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    # Users can view their own profile; superadmin can view all
    if not current_user.is_superadmin and current_user.username != username:
        raise HTTPException(status_code=403, detail="Not authorized.")
    user = db.query(User).filter(User.username == username).first()
    if not user:
        raise HTTPException(status_code=404, detail="User not found.")
    return _user_to_read(user)


@router.put("/{username}", response_model=UserRead)
def update_user(
    username: str,
    payload: UserUpdate,
    db: Session = Depends(get_db),
    _: User = Depends(require_superadmin),
):
    user = db.query(User).filter(User.username == username).first()
    if not user:
        raise HTTPException(status_code=404, detail="User not found.")
    if payload.is_active is not None:
        user.is_active = payload.is_active
    if payload.allowed_tags is not None:
        user.allowed_tags = json.dumps(payload.allowed_tags)
    if payload.password is not None:
        user.hashed_password = hash_password(payload.password)
    db.commit()
    db.refresh(user)
    return _user_to_read(user)


@router.delete("/{username}", status_code=status.HTTP_204_NO_CONTENT)
def delete_user(
    username: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_superadmin),
):
    if username == current_user.username:
        raise HTTPException(status_code=400, detail="Cannot delete your own account.")
    user = db.query(User).filter(User.username == username).first()
    if not user:
        raise HTTPException(status_code=404, detail="User not found.")
    db.delete(user)
    db.commit()


# ─── Helpers ─────────────────────────────────────────────────────────────────

def _user_to_read(user: User) -> UserRead:
    return UserRead(
        id=user.id,
        username=user.username,
        is_superadmin=user.is_superadmin,
        allowed_tags=user.allowed_tags_list,
        is_active=user.is_active,
        created_at=user.created_at,
    )
