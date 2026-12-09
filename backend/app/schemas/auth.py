"""Authentication and Cognito user lifecycle schemas."""

from typing import Optional
from pydantic import BaseModel, Field


class LoginRequest(BaseModel):
    username: str = Field(..., min_length=1, max_length=255)  # Email for Cognito users, or 'admin'
    password: str = Field(..., min_length=1, max_length=128)


class RegisterRequest(BaseModel):
    email: str = Field(..., min_length=5, max_length=255)
    password: str = Field(..., min_length=8, max_length=128)


class VerifyEmailRequest(BaseModel):
    email: str = Field(..., min_length=5, max_length=255)
    code: str = Field(..., min_length=4, max_length=16)


class ResendCodeRequest(BaseModel):
    email: str = Field(..., min_length=5, max_length=255)


class ForgotPasswordRequest(BaseModel):
    email: str = Field(..., min_length=5, max_length=255)


class ResetPasswordRequest(BaseModel):
    email: str = Field(..., min_length=5, max_length=255)
    code: str = Field(..., min_length=4, max_length=16)
    new_password: str = Field(..., min_length=8, max_length=128)


class MfaChallengeRequest(BaseModel):
    email: str = Field(..., min_length=5, max_length=255)
    session: str = Field(..., min_length=10)
    code: str = Field(..., min_length=6, max_length=8)
    challenge_name: str = "SOFTWARE_TOKEN_MFA"


class MfaVerifyRequest(BaseModel):
    code: str = Field(..., min_length=6, max_length=8)


class TokenResponse(BaseModel):
    access_token: str = ""
    token_type: str = "bearer"
    expires_in_minutes: int = 60
    username: str
    email: Optional[str] = None
    role: str
    auth_provider: str
    mfa_required: bool = False
    challenge_name: Optional[str] = None
    session: Optional[str] = None


class UserInfo(BaseModel):
    id: int
    username: str
    email: Optional[str] = None
    role: str
    account_status: str
    auth_provider: str
    mfa_enabled: bool = False
    created_at: Optional[str] = None
