"""Authentication, password hashing, local Admin JWT, and Cognito RS256 JWKS verification."""

from datetime import datetime, timedelta, timezone
import hashlib
import hmac
import logging
import secrets
from typing import Any, Dict, Optional

import jwt
from jwt import PyJWKClient

from app.core.config import get_settings


logger = logging.getLogger("cloudpulse.security")

PBKDF2_ITERATIONS = 200_000
_jwks_client: Optional[PyJWKClient] = None
_jwks_url_cached: Optional[str] = None


def hash_password(password: str) -> str:
    """Hash a password using PBKDF2-HMAC-SHA256 with a random salt (local admin only)."""
    salt = secrets.token_hex(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt.encode("utf-8"), PBKDF2_ITERATIONS)
    return f"pbkdf2_sha256${PBKDF2_ITERATIONS}${salt}${digest.hex()}"


def verify_password(password: str, stored_hash: str) -> bool:
    """Verify a plaintext password against a stored PBKDF2-HMAC-SHA256 hash."""
    try:
        algorithm, iterations_str, salt, expected_hex = stored_hash.split("$", 3)
        if algorithm != "pbkdf2_sha256":
            return False
        iterations = int(iterations_str)
    except ValueError:
        return False

    digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt.encode("utf-8"), iterations)
    return hmac.compare_digest(digest.hex(), expected_hex)


def create_access_token(
    subject: str,
    role: str = "admin",
    user_id: int | None = None,
    expires_delta: timedelta | None = None,
) -> str:
    """Create a signed HS256 JWT access token for local Admin sessions."""
    settings = get_settings()
    expire = datetime.now(timezone.utc) + (
        expires_delta or timedelta(minutes=settings.access_token_expire_minutes)
    )
    payload: Dict[str, Any] = {
        "sub": subject,
        "role": role,
        "auth_provider": "local_admin",
        "iat": datetime.now(timezone.utc),
        "exp": expire,
    }
    if user_id is not None:
        payload["uid"] = user_id
    return jwt.encode(payload, settings.secret_key, algorithm=settings.jwt_algorithm)


def decode_local_access_token(token: str) -> Dict[str, Any]:
    """Decode and validate a local Admin HS256 JWT token."""
    settings = get_settings()
    return jwt.decode(token, settings.secret_key, algorithms=[settings.jwt_algorithm])


def _get_jwks_client() -> PyJWKClient:
    global _jwks_client, _jwks_url_cached
    settings = get_settings()
    url = settings.cognito_jwks_url
    if _jwks_client is None or _jwks_url_cached != url:
        _jwks_client = PyJWKClient(url, cache_keys=True, lifespan=3600)
        _jwks_url_cached = url
    return _jwks_client


def decode_cognito_token(token: str, expected_token_use: str = "access") -> Dict[str, Any]:
    """Validate an Amazon Cognito RS256 JWT using Cognito's public JWKS endpoint."""
    settings = get_settings()
    if not settings.cognito_enabled:
        raise jwt.InvalidTokenError("Amazon Cognito is not configured.")

    jwks_client = _get_jwks_client()
    signing_key = jwks_client.get_signing_key_from_jwt(token)

    # Cognito access tokens carry 'client_id' (no 'aud'); ID tokens carry 'aud'
    options = {"verify_aud": False}
    claims = jwt.decode(
        token,
        signing_key.key,
        algorithms=["RS256"],
        issuer=settings.cognito_issuer,
        options=options,
    )

    token_use = claims.get("token_use")
    if expected_token_use and token_use != expected_token_use:
        raise jwt.InvalidTokenError(f"Unexpected Cognito token_use '{token_use}'.")

    if token_use == "access":
        if claims.get("client_id") != settings.cognito_app_client_id:
            raise jwt.InvalidTokenError("Cognito access token client_id mismatch.")
    elif token_use == "id":
        if claims.get("aud") != settings.cognito_app_client_id:
            raise jwt.InvalidTokenError("Cognito ID token audience mismatch.")

    return claims


def decode_any_token(token: str) -> Dict[str, Any]:
    """Inspect unverified header to dispatch safely between RS256 Cognito tokens and HS256 local admin tokens."""
    header = jwt.get_unverified_header(token)
    alg = header.get("alg", "")
    if alg == "RS256":
        return decode_cognito_token(token, expected_token_use="access")
    if alg == "HS256":
        return decode_local_access_token(token)
    raise jwt.InvalidTokenError(f"Unsupported token algorithm '{alg}'.")
