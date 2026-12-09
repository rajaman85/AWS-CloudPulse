"""FastAPI dependencies for authentication (HTTP-only cookies + Bearer JWT) and RBAC."""

from fastapi import Depends, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
import jwt
from sqlalchemy.orm import Session

from app.core.security import decode_any_token
from app.db.database import get_db
from app.db.models import User


bearer_scheme = HTTPBearer(auto_error=False)
ACCESS_COOKIE_NAME = "cp_access_token"
REFRESH_COOKIE_NAME = "cp_refresh_token"


def extract_raw_token(
    request: Request,
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
) -> str:
    """Extract JWT from Authorization Bearer header or secure HTTP-only cookie."""
    if credentials and credentials.credentials:
        return credentials.credentials
    cookie_token = request.cookies.get(ACCESS_COOKIE_NAME)
    if cookie_token:
        return cookie_token
    raise HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Authentication credentials were not provided.",
        headers={"WWW-Authenticate": "Bearer"},
    )


def get_current_user(
    raw_token: str = Depends(extract_raw_token),
    db: Session = Depends(get_db),
) -> User:
    """Validate local Admin HS256 JWT or Cognito RS256 access token and resolve backend user row."""
    try:
        payload = decode_any_token(raw_token)
    except jwt.ExpiredSignatureError:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Session expired. Please sign in again.")
    except jwt.InvalidTokenError as exc:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail=f"Invalid authentication token: {exc}")

    # Cognito RS256 access tokens carry 'sub' (UUID) and 'token_use': 'access'
    if payload.get("token_use") == "access":
        sub = payload.get("sub")
        if not sub:
            raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Cognito token missing sub claim.")
        user = db.query(User).filter(User.cognito_sub == sub, User.is_active.is_(True)).first()
        if user is None:
            # First API call with a valid Cognito token where local user row wasn't created yet
            user = User(
                username=f"cognito_{sub[:12]}",
                cognito_sub=sub,
                role="user",
                account_status="active",
                is_active=True,
            )
            db.add(user)
            db.commit()
            db.refresh(user)
        if user.account_status in {"disabled", "deleted"}:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="User account is inactive.")
        return user

    # Local Admin HS256 JWT
    username = payload.get("sub")
    if not username:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid token subject.")
    user = db.query(User).filter(User.username == username, User.is_active.is_(True)).first()
    if user is None:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="User account is inactive or missing.")
    return user


def require_admin(current_user: User = Depends(get_current_user)) -> User:
    """Strictly enforce administrator role on the backend (never trust frontend-only checks)."""
    if current_user.role != "admin":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Administrator role is required for this endpoint.",
        )
    return current_user
