"""Authentication endpoints supporting Amazon Cognito User Pools and preserved Admin login."""

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from fastapi.security import HTTPAuthorizationCredentials
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.api.deps import (
    ACCESS_COOKIE_NAME,
    REFRESH_COOKIE_NAME,
    bearer_scheme,
    extract_raw_token,
    get_current_user,
)
from app.core.config import get_settings
from app.core.security import create_access_token, decode_cognito_token, verify_password
from app.db.database import get_db
from app.db.models import AuditLog, User
from app.schemas.auth import (
    ForgotPasswordRequest,
    LoginRequest,
    MfaChallengeRequest,
    MfaVerifyRequest,
    RegisterRequest,
    ResendCodeRequest,
    ResetPasswordRequest,
    TokenResponse,
    UserInfo,
    VerifyEmailRequest,
)
from app.services import cognito_service
from app.services.aws_client import clear_tenant_cache, invalidate_customer_session, utcnow


router = APIRouter(prefix="/auth", tags=["auth"])


def _set_auth_cookies(response: Response, access_token: str, refresh_token: str | None = None, max_age: int = 3600) -> None:
    settings = get_settings()
    response.set_cookie(
        key=ACCESS_COOKIE_NAME,
        value=access_token,
        httponly=True,
        samesite="lax",
        secure=settings.cookie_secure,
        max_age=max_age,
        path="/",
    )
    if refresh_token:
        response.set_cookie(
            key=REFRESH_COOKIE_NAME,
            value=refresh_token,
            httponly=True,
            samesite="lax",
            secure=settings.cookie_secure,
            max_age=30 * 24 * 3600,
            path="/",
        )


def _clear_auth_cookies(response: Response) -> None:
    response.delete_cookie(ACCESS_COOKIE_NAME, path="/")
    response.delete_cookie(REFRESH_COOKIE_NAME, path="/")


@router.post("/register")
def register(body: RegisterRequest, db: Session = Depends(get_db)):
    email = body.email.strip().lower()
    try:
        res = cognito_service.register_user(email=email, password=body.password)
    except cognito_service.CognitoError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message)

    sub = res.get("user_sub")
    confirmed = res.get("user_confirmed", False)
    status_val = "active" if confirmed else "pending_verification"

    existing = db.query(User).filter((User.email == email) | (User.cognito_sub == sub)).first()
    if existing is None:
        existing = User(
            username=email,
            cognito_sub=sub,
            email=email,
            role="user",
            account_status=status_val,
            is_active=True,
        )
        db.add(existing)
    else:
        existing.cognito_sub = sub or existing.cognito_sub
        existing.email = email
        existing.account_status = status_val
        existing.is_active = True

    db.add(AuditLog(actor=email, action="user_register", status="success", detail=f"status={status_val}"))
    db.commit()

    return {
        "registered": True,
        "email": email,
        "verification_required": not confirmed,
        "message": "Registration succeeded. Check your email for the Cognito verification code.",
    }


@router.post("/verify-email")
def verify_email(body: VerifyEmailRequest, db: Session = Depends(get_db)):
    email = body.email.strip().lower()
    try:
        cognito_service.confirm_email(email=email, code=body.code)
    except cognito_service.CognitoError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message)

    user = db.query(User).filter(User.email == email).first()
    if user:
        user.account_status = "active"
        db.add(AuditLog(user_id=user.id, actor=email, action="email_verified", status="success", detail="Cognito email verified"))
        db.commit()
    return {"verified": True, "message": "Email verified. You can now sign in."}


@router.post("/resend-code")
def resend_code(body: ResendCodeRequest):
    email = body.email.strip().lower()
    try:
        cognito_service.resend_verification_code(email=email)
    except cognito_service.CognitoError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message)
    return {"sent": True, "message": "Verification code resent to your email."}


@router.post("/login", response_model=TokenResponse)
def login(body: LoginRequest, response: Response, db: Session = Depends(get_db)):
    identifier = body.username.strip()
    settings = get_settings()

    # 1. Preserved local administrator login (case-insensitive username, never stored in Cognito)
    local_user = (
        db.query(User)
        .filter(func.lower(User.username) == identifier.lower(), User.password_hash.is_not(None))
        .first()
    )
    if local_user is not None:
        if not local_user.is_active or not verify_password(body.password, local_user.password_hash or ""):
            db.add(AuditLog(user_id=local_user.id, actor=identifier, action="login", status="failed", detail="Invalid admin password"))
            db.commit()
            raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid username or password.")

        token = create_access_token(subject=local_user.username, role=local_user.role, user_id=local_user.id)
        local_user.last_login_at = utcnow()
        db.add(AuditLog(user_id=local_user.id, actor=local_user.username, action="login", status="success", detail="Admin JWT issued"))
        db.commit()
        _set_auth_cookies(response, token, max_age=settings.access_token_expire_minutes * 60)
        return TokenResponse(
            access_token=token,
            expires_in_minutes=settings.access_token_expire_minutes,
            username=local_user.username,
            email=local_user.email,
            role=local_user.role,
            auth_provider="local_admin",
        )

    # 2. Standard customer authentication via shared Amazon Cognito User Pool
    email = identifier.lower()
    try:
        auth_res = cognito_service.login_with_password(email=email, password=body.password)
    except cognito_service.CognitoError as exc:
        db.add(AuditLog(actor=email, action="login", status="failed", detail=f"Cognito login failed ({exc.code})"))
        db.commit()
        raise HTTPException(status_code=exc.status_code, detail=exc.message)

    if auth_res.get("mfa_required"):
        return TokenResponse(
            username=email,
            email=email,
            role="user",
            auth_provider="cognito",
            mfa_required=True,
            challenge_name=auth_res.get("challenge_name"),
            session=auth_res.get("session"),
        )

    return _finalize_cognito_login(db, response, email, auth_res)


@router.post("/mfa/challenge", response_model=TokenResponse)
def mfa_challenge(body: MfaChallengeRequest, response: Response, db: Session = Depends(get_db)):
    email = body.email.strip().lower()
    try:
        auth_res = cognito_service.respond_to_mfa_challenge(
            email=email,
            session=body.session,
            totp_code=body.code,
            challenge_name=body.challenge_name,
        )
    except cognito_service.CognitoError as exc:
        db.add(AuditLog(actor=email, action="mfa_challenge", status="failed", detail=f"MFA challenge failed ({exc.code})"))
        db.commit()
        raise HTTPException(status_code=exc.status_code, detail=exc.message)

    return _finalize_cognito_login(db, response, email, auth_res)


def _finalize_cognito_login(db: Session, response: Response, email: str, auth_res: dict) -> TokenResponse:
    access_token = auth_res["access_token"]
    claims = decode_cognito_token(access_token, expected_token_use="access")
    sub = claims["sub"]

    user = db.query(User).filter((User.cognito_sub == sub) | (User.email == email)).first()
    if user is None:
        user = User(
            username=email,
            cognito_sub=sub,
            email=email,
            role="user",
            account_status="active",
            is_active=True,
        )
        db.add(user)
    else:
        user.cognito_sub = sub
        user.email = email
        user.username = email
        user.account_status = "active"
        user.is_active = True

    user.last_login_at = utcnow()
    db.flush()
    db.add(AuditLog(user_id=user.id, actor=email, action="login", status="success", detail="Cognito session established"))
    db.commit()
    db.refresh(user)

    expires_min = max(1, int(auth_res.get("expires_in", 3600)) // 60)
    _set_auth_cookies(
        response,
        access_token=access_token,
        refresh_token=auth_res.get("refresh_token"),
        max_age=int(auth_res.get("expires_in", 3600)),
    )
    return TokenResponse(
        access_token=access_token,
        expires_in_minutes=expires_min,
        username=user.username,
        email=user.email,
        role=user.role,
        auth_provider="cognito",
    )


@router.post("/refresh", response_model=TokenResponse)
def refresh_auth_token(request: Request, response: Response, db: Session = Depends(get_db)):
    refresh_token = request.cookies.get(REFRESH_COOKIE_NAME)
    if not refresh_token:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Refresh token not available.")

    # Optional sub for SECRET_HASH
    sub_hint = None
    access_cookie = request.cookies.get(ACCESS_COOKIE_NAME)
    if access_cookie:
        try:
            claims = decode_cognito_token(access_cookie, expected_token_use="access")
            sub_hint = claims.get("username") or claims.get("sub")
        except Exception:
            sub_hint = None

    try:
        res = cognito_service.refresh_session(refresh_token=refresh_token, cognito_username_for_hash=sub_hint)
    except cognito_service.CognitoError as exc:
        _clear_auth_cookies(response)
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail=exc.message)

    access_token = res["access_token"]
    claims = decode_cognito_token(access_token, expected_token_use="access")
    sub = claims["sub"]
    user = db.query(User).filter(User.cognito_sub == sub).first()
    if not user:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="User not found.")

    _set_auth_cookies(response, access_token=access_token, max_age=int(res.get("expires_in", 3600)))
    return TokenResponse(
        access_token=access_token,
        expires_in_minutes=max(1, int(res.get("expires_in", 3600)) // 60),
        username=user.username,
        email=user.email,
        role=user.role,
        auth_provider="cognito",
    )


@router.post("/logout")
def logout(
    request: Request,
    response: Response,
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    db: Session = Depends(get_db),
):
    token = (credentials.credentials if credentials else None) or request.cookies.get(ACCESS_COOKIE_NAME)
    if token and "." in token:
        try:
            claims = decode_cognito_token(token, expected_token_use="access")
            cognito_service.logout_cognito(token)
            user = db.query(User).filter(User.cognito_sub == claims.get("sub")).first()
            if user:
                invalidate_customer_session(user.id)
                db.add(AuditLog(user_id=user.id, actor=user.email or user.username, action="logout", status="success", detail="Signed out"))
                db.commit()
        except Exception:
            pass
    _clear_auth_cookies(response)
    return {"logged_out": True}


@router.post("/forgot-password")
def forgot_password(body: ForgotPasswordRequest):
    email = body.email.strip().lower()
    try:
        cognito_service.forgot_password(email=email)
    except cognito_service.CognitoError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message)
    return {"sent": True, "message": "If the account exists, a password reset code has been sent to your email."}


@router.post("/reset-password")
def reset_password(body: ResetPasswordRequest):
    email = body.email.strip().lower()
    try:
        cognito_service.confirm_forgot_password(email=email, code=body.code, new_password=body.new_password)
    except cognito_service.CognitoError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message)
    return {"reset": True, "message": "Password updated successfully. You may now sign in."}


@router.get("/me", response_model=UserInfo)
def get_me(
    current_user: User = Depends(get_current_user),
    raw_token: str = Depends(extract_raw_token),
):
    provider = "cognito" if current_user.cognito_sub else "local_admin"
    mfa_enabled = False
    email = current_user.email
    if provider == "cognito":
        try:
            profile = cognito_service.get_cognito_user_profile(raw_token)
            mfa_enabled = bool(profile.get("mfa_enabled", False))
            email = profile.get("email") or email
        except Exception:
            pass

    return UserInfo(
        id=current_user.id,
        username=current_user.username,
        email=email,
        role=current_user.role,
        account_status=current_user.account_status,
        auth_provider=provider,
        mfa_enabled=mfa_enabled,
        created_at=current_user.created_at.isoformat() if current_user.created_at else None,
    )


@router.post("/mfa/setup")
def setup_mfa(
    current_user: User = Depends(get_current_user),
    raw_token: str = Depends(extract_raw_token),
):
    if not current_user.cognito_sub:
        raise HTTPException(status_code=400, detail="TOTP MFA setup is supported for Cognito user accounts.")
    try:
        secret_code = cognito_service.setup_totp_mfa(raw_token)
    except cognito_service.CognitoError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message)
    label = current_user.email or current_user.username
    otpauth_uri = f"otpauth://totp/CloudPulse:{label}?secret={secret_code}&issuer=CloudPulse"
    return {"secret_code": secret_code, "otpauth_uri": otpauth_uri}


@router.post("/mfa/verify")
def verify_mfa(
    body: MfaVerifyRequest,
    current_user: User = Depends(get_current_user),
    raw_token: str = Depends(extract_raw_token),
    db: Session = Depends(get_db),
):
    if not current_user.cognito_sub:
        raise HTTPException(status_code=400, detail="TOTP MFA setup is supported for Cognito user accounts.")
    try:
        cognito_service.verify_and_enable_totp_mfa(raw_token, body.code)
    except cognito_service.CognitoError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message)
    db.add(AuditLog(user_id=current_user.id, actor=current_user.email or current_user.username, action="mfa_enabled", status="success", detail="TOTP MFA enabled"))
    db.commit()
    return {"mfa_enabled": True}


@router.post("/mfa/disable")
def disable_mfa(
    current_user: User = Depends(get_current_user),
    raw_token: str = Depends(extract_raw_token),
    db: Session = Depends(get_db),
):
    if not current_user.cognito_sub:
        raise HTTPException(status_code=400, detail="TOTP MFA is only applicable to Cognito accounts.")
    try:
        cognito_service.disable_totp_mfa(raw_token)
    except cognito_service.CognitoError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message)
    db.add(AuditLog(user_id=current_user.id, actor=current_user.email or current_user.username, action="mfa_disabled", status="success", detail="TOTP MFA disabled"))
    db.commit()
    return {"mfa_enabled": False}


@router.delete("/account")
def delete_my_account(
    response: Response,
    current_user: User = Depends(get_current_user),
    raw_token: str = Depends(extract_raw_token),
    db: Session = Depends(get_db),
):
    if current_user.role == "admin":
        raise HTTPException(status_code=403, detail="Platform administrator account cannot be deleted via self-service.")
    if current_user.cognito_sub:
        try:
            cognito_service.delete_cognito_user(raw_token)
        except cognito_service.CognitoError as exc:
            raise HTTPException(status_code=exc.status_code, detail=exc.message)

    invalidate_customer_session(current_user.id)
    clear_tenant_cache(db, current_user.id)
    actor_label = f"deleted_user_{current_user.id}"
    db.delete(current_user)
    db.add(AuditLog(actor=actor_label, action="account_deleted", status="success", detail="User account and tenant AWS connections purged"))
    db.commit()
    _clear_auth_cookies(response)
    return {"deleted": True}
