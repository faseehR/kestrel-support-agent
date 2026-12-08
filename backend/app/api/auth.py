from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.db import get_db
from app.models import User
from app.rate_limit import rate_limit
from app.schemas import LoginRequest, RegisterRequest, TokenResponse, UserOut
from app.security import create_access_token, get_current_user, hash_password, verify_password
from app.services import audit

router = APIRouter(prefix="/api/auth", tags=["auth"])


def user_out(user: User) -> UserOut:
    return UserOut(id=user.id, email=user.email, full_name=user.full_name, role=user.role)


@router.post("/register", response_model=TokenResponse, status_code=201, dependencies=[Depends(rate_limit)])
def register(body: RegisterRequest, db: Session = Depends(get_db)) -> TokenResponse:
    email = body.email.lower()
    if db.scalar(select(User.id).where(func.lower(User.email) == email)):
        raise HTTPException(status.HTTP_409_CONFLICT, "An account with this email already exists")
    # Self-registration can only ever create customers; admins are created by seed/ops.
    user = User(email=email, full_name=body.full_name.strip(), password_hash=hash_password(body.password), role="customer")
    db.add(user)
    db.commit()
    return TokenResponse(access_token=create_access_token(user), user=user_out(user))


@router.post("/login", response_model=TokenResponse, dependencies=[Depends(rate_limit)])
def login(body: LoginRequest, db: Session = Depends(get_db)) -> TokenResponse:
    user = db.scalar(select(User).where(func.lower(User.email) == body.email.lower()))
    if user is None or not verify_password(body.password, user.password_hash):
        audit.record(db, actor=user, action="login_failed", target_type="user",
                     target_id=str(user.id) if user else None, outcome="denied")
        db.commit()
        # Same message for "no such user" and "wrong password" (prevents account discovery).
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Incorrect email or password")
    return TokenResponse(access_token=create_access_token(user), user=user_out(user))


@router.get("/me", response_model=UserOut)
def me(user: User = Depends(get_current_user)) -> UserOut:
    return user_out(user)
