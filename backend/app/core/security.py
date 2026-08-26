import hashlib
import uuid
from datetime import UTC, datetime, timedelta

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerifyMismatchError

from app.core.config import get_settings

password_hasher = PasswordHasher()


def hash_password(password: str) -> str:
    return password_hasher.hash(password)


def verify_password(password: str, password_hash: str) -> bool:
    try:
        return password_hasher.verify(password_hash, password)
    except (VerifyMismatchError, InvalidHashError):
        return False


def _token(subject: str, token_type: str, expires_delta: timedelta) -> tuple[str, datetime, str]:
    settings = get_settings()
    now = datetime.now(UTC)
    expires_at = now + expires_delta
    jti = str(uuid.uuid4())
    encoded = jwt.encode(
        {"sub": subject, "type": token_type, "jti": jti, "iat": now, "exp": expires_at},
        settings.jwt_secret,
        algorithm="HS256",
    )
    return encoded, expires_at, jti


def create_access_token(user_id: str) -> tuple[str, datetime]:
    settings = get_settings()
    token, expires, _ = _token(
        user_id, "access", timedelta(minutes=settings.jwt_access_token_expire_minutes)
    )
    return token, expires


def create_refresh_token(user_id: str) -> tuple[str, datetime, str]:
    settings = get_settings()
    return _token(user_id, "refresh", timedelta(days=settings.jwt_refresh_token_expire_days))


def decode_token(token: str, expected_type: str) -> dict:
    payload = jwt.decode(token, get_settings().jwt_secret, algorithms=["HS256"])
    if payload.get("type") != expected_type or not payload.get("sub"):
        raise jwt.InvalidTokenError("Unexpected token type")
    return payload


def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()

