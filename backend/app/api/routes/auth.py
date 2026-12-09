"""Authentication endpoints."""

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.core.config import get_settings
from app.core.security import create_access_token, verify_password
from app.db.database import get_db
from app.db.models import AuditLog, User
from app.schemas.auth import LoginRequest, TokenResponse, UserInfo


router = APIRouter(prefix="/auth", tags=["auth"])


@router.post("/login", response_model=TokenResponse)
def login(body: LoginRequest, db: Session = Depends(get_db)):
    user = db.query(User).filter(User.username == body.username.strip()).first()
    if user is None or not user.is_active or not verify_password(body.password, user.password_hash):
        db.add(AuditLog(actor=body.username.strip(), action="login", status="failed", detail="Invalid credentials"))
        db.commit()
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid username or password.")

    settings = get_settings()
    token = create_access_token(subject=user.username, role=user.role)
    db.add(AuditLog(actor=user.username, action="login", status="success", detail="JWT issued"))
    db.commit()
    return TokenResponse(
        access_token=token,
        expires_in_minutes=settings.access_token_expire_minutes,
        username=user.username,
        role=user.role,
    )


@router.get("/me", response_model=UserInfo)
def get_me(current_user: User = Depends(get_current_user)):
    return UserInfo(username=current_user.username, role=current_user.role)
