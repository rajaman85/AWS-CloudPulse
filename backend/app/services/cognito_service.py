"""Amazon Cognito User Pool service wrapper for CloudPulse V2."""

import base64
import hashlib
import hmac
import logging
from typing import Any, Dict, Optional

import boto3
from botocore.config import Config
from botocore.exceptions import ClientError

from app.core.config import get_settings


logger = logging.getLogger("cloudpulse.cognito")


class CognitoError(Exception):
    """Domain error for Cognito authentication operations."""

    def __init__(self, message: str, code: str = "CognitoError", status_code: int = 400):
        super().__init__(message)
        self.message = message
        self.code = code
        self.status_code = status_code


def _secret_hash(username: str) -> Optional[str]:
    settings = get_settings()
    secret = settings.cognito_app_client_secret.strip()
    if not secret:
        return None
    msg = (username + settings.cognito_app_client_id).encode("utf-8")
    digest = hmac.new(secret.encode("utf-8"), msg, hashlib.sha256).digest()
    return base64.b64encode(digest).decode("utf-8")


def _cognito_client():
    settings = get_settings()
    if not settings.cognito_enabled:
        raise CognitoError(
            "Amazon Cognito is not configured on this server.",
            code="CognitoNotConfigured",
            status_code=503,
        )
    return boto3.client(
        "cognito-idp",
        region_name=settings.cognito_region,
        config=Config(connect_timeout=5, read_timeout=15, retries={"max_attempts": 2}),
    )


def _map_client_error(exc: ClientError) -> CognitoError:
    err = exc.response.get("Error", {})
    code = err.get("Code", "CognitoClientError")
    msg = err.get("Message", str(exc))
    status = 400
    if code in {"NotAuthorizedException", "UserNotFoundException"}:
        status = 401
    elif code in {"UsernameExistsException"}:
        status = 409
    elif code in {"LimitExceededException", "TooManyRequestsException"}:
        status = 429
    return CognitoError(message=msg, code=code, status_code=status)


def register_user(email: str, password: str) -> Dict[str, Any]:
    """Register a new user in the shared Cognito User Pool."""
    settings = get_settings()
    client = _cognito_client()
    kwargs: Dict[str, Any] = {
        "ClientId": settings.cognito_app_client_id,
        "Username": email,
        "Password": password,
        "UserAttributes": [{"Name": "email", "Value": email}],
    }
    sh = _secret_hash(email)
    if sh:
        kwargs["SecretHash"] = sh
    try:
        resp = client.sign_up(**kwargs)
        return {
            "user_sub": resp.get("UserSub"),
            "user_confirmed": bool(resp.get("UserConfirmed", False)),
        }
    except ClientError as exc:
        raise _map_client_error(exc) from exc


def confirm_email(email: str, code: str) -> None:
    """Confirm a user's email verification code."""
    settings = get_settings()
    client = _cognito_client()
    kwargs: Dict[str, Any] = {
        "ClientId": settings.cognito_app_client_id,
        "Username": email,
        "ConfirmationCode": code.strip(),
    }
    sh = _secret_hash(email)
    if sh:
        kwargs["SecretHash"] = sh
    try:
        client.confirm_sign_up(**kwargs)
    except ClientError as exc:
        raise _map_client_error(exc) from exc


def resend_verification_code(email: str) -> None:
    """Resend email verification code."""
    settings = get_settings()
    client = _cognito_client()
    kwargs: Dict[str, Any] = {
        "ClientId": settings.cognito_app_client_id,
        "Username": email,
    }
    sh = _secret_hash(email)
    if sh:
        kwargs["SecretHash"] = sh
    try:
        client.resend_confirmation_code(**kwargs)
    except ClientError as exc:
        raise _map_client_error(exc) from exc


def login_with_password(email: str, password: str) -> Dict[str, Any]:
    """Authenticate a Cognito user using USER_PASSWORD_AUTH (supports TOTP MFA challenge)."""
    settings = get_settings()
    client = _cognito_client()
    auth_params: Dict[str, str] = {"USERNAME": email, "PASSWORD": password}
    sh = _secret_hash(email)
    if sh:
        auth_params["SECRET_HASH"] = sh
    try:
        resp = client.initiate_auth(
            ClientId=settings.cognito_app_client_id,
            AuthFlow="USER_PASSWORD_AUTH",
            AuthParameters=auth_params,
        )
        if resp.get("ChallengeName"):
            return {
                "mfa_required": True,
                "challenge_name": resp["ChallengeName"],
                "session": resp.get("Session", ""),
            }
        result = resp.get("AuthenticationResult", {})
        return {
            "mfa_required": False,
            "access_token": result["AccessToken"],
            "id_token": result.get("IdToken"),
            "refresh_token": result.get("RefreshToken"),
            "expires_in": int(result.get("ExpiresIn", 3600)),
        }
    except ClientError as exc:
        raise _map_client_error(exc) from exc


def respond_to_mfa_challenge(email: str, session: str, totp_code: str, challenge_name: str = "SOFTWARE_TOKEN_MFA") -> Dict[str, Any]:
    """Complete a Cognito TOTP MFA login challenge."""
    settings = get_settings()
    client = _cognito_client()
    responses = {"USERNAME": email, "SOFTWARE_TOKEN_MFA_CODE": totp_code.strip()}
    sh = _secret_hash(email)
    if sh:
        responses["SECRET_HASH"] = sh
    try:
        resp = client.respond_to_auth_challenge(
            ClientId=settings.cognito_app_client_id,
            ChallengeName=challenge_name,
            Session=session,
            ChallengeResponses=responses,
        )
        result = resp.get("AuthenticationResult", {})
        return {
            "access_token": result["AccessToken"],
            "id_token": result.get("IdToken"),
            "refresh_token": result.get("RefreshToken"),
            "expires_in": int(result.get("ExpiresIn", 3600)),
        }
    except ClientError as exc:
        raise _map_client_error(exc) from exc


def refresh_session(refresh_token: str, cognito_username_for_hash: Optional[str] = None) -> Dict[str, Any]:
    """Refresh Cognito access token using REFRESH_TOKEN_AUTH."""
    settings = get_settings()
    client = _cognito_client()
    auth_params: Dict[str, str] = {"REFRESH_TOKEN": refresh_token}
    if cognito_username_for_hash:
        sh = _secret_hash(cognito_username_for_hash)
        if sh:
            auth_params["SECRET_HASH"] = sh
    try:
        resp = client.initiate_auth(
            ClientId=settings.cognito_app_client_id,
            AuthFlow="REFRESH_TOKEN_AUTH",
            AuthParameters=auth_params,
        )
        result = resp.get("AuthenticationResult", {})
        return {
            "access_token": result["AccessToken"],
            "id_token": result.get("IdToken"),
            "expires_in": int(result.get("ExpiresIn", 3600)),
        }
    except ClientError as exc:
        raise _map_client_error(exc) from exc


def forgot_password(email: str) -> None:
    """Trigger Cognito forgot password verification code email."""
    settings = get_settings()
    client = _cognito_client()
    kwargs: Dict[str, Any] = {"ClientId": settings.cognito_app_client_id, "Username": email}
    sh = _secret_hash(email)
    if sh:
        kwargs["SecretHash"] = sh
    try:
        client.forgot_password(**kwargs)
    except ClientError as exc:
        raise _map_client_error(exc) from exc


def confirm_forgot_password(email: str, code: str, new_password: str) -> None:
    """Complete password reset using Cognito confirmation code."""
    settings = get_settings()
    client = _cognito_client()
    kwargs: Dict[str, Any] = {
        "ClientId": settings.cognito_app_client_id,
        "Username": email,
        "ConfirmationCode": code.strip(),
        "Password": new_password,
    }
    sh = _secret_hash(email)
    if sh:
        kwargs["SecretHash"] = sh
    try:
        client.confirm_forgot_password(**kwargs)
    except ClientError as exc:
        raise _map_client_error(exc) from exc


def get_cognito_user_profile(access_token: str) -> Dict[str, Any]:
    """Fetch user attributes and MFA status from Cognito using the user's AccessToken."""
    client = _cognito_client()
    try:
        resp = client.get_user(AccessToken=access_token)
        attrs = {a["Name"]: a["Value"] for a in resp.get("UserAttributes", [])}
        mfa_settings = resp.get("UserMFASettingList", []) or []
        return {
            "username": resp.get("Username"),
            "email": attrs.get("email"),
            "email_verified": attrs.get("email_verified") == "true",
            "mfa_enabled": "SOFTWARE_TOKEN_MFA" in mfa_settings,
            "preferred_mfa": resp.get("PreferredMfaSetting"),
        }
    except ClientError as exc:
        raise _map_client_error(exc) from exc


def setup_totp_mfa(access_token: str) -> str:
    """Generate a TOTP secret code for authenticator app enrollment."""
    client = _cognito_client()
    try:
        resp = client.associate_software_token(AccessToken=access_token)
        return resp["SecretCode"]
    except ClientError as exc:
        raise _map_client_error(exc) from exc


def verify_and_enable_totp_mfa(access_token: str, totp_code: str) -> None:
    """Verify initial TOTP code and enable SOFTWARE_TOKEN_MFA as preferred."""
    client = _cognito_client()
    try:
        client.verify_software_token(AccessToken=access_token, UserCode=totp_code.strip(), FriendlyDeviceName="CloudPulse-Authenticator")
        client.set_user_mfa_preference(
            SoftwareTokenMfaSettings={"Enabled": True, "PreferredMfa": True},
            AccessToken=access_token,
        )
    except ClientError as exc:
        raise _map_client_error(exc) from exc


def disable_totp_mfa(access_token: str) -> None:
    """Disable optional TOTP MFA for the signed-in Cognito user."""
    client = _cognito_client()
    try:
        client.set_user_mfa_preference(
            SoftwareTokenMfaSettings={"Enabled": False, "PreferredMfa": False},
            AccessToken=access_token,
        )
    except ClientError as exc:
        raise _map_client_error(exc) from exc


def logout_cognito(access_token: str) -> None:
    """Sign out globally in Cognito (best-effort)."""
    try:
        client = _cognito_client()
        client.global_sign_out(AccessToken=access_token)
    except Exception as exc:
        logger.debug("Cognito global_sign_out skipped: %s", exc)


def delete_cognito_user(access_token: str) -> None:
    """Delete the signed-in user from Cognito User Pool."""
    client = _cognito_client()
    try:
        client.delete_user(AccessToken=access_token)
    except ClientError as exc:
        raise _map_client_error(exc) from exc
