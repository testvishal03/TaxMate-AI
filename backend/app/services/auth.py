from datetime import UTC, datetime

import jwt
from sqlalchemy.orm import Session

from app.core.exceptions import AppError
from app.core.logging import log_event
from app.core.security import (create_access_token, create_refresh_token, decode_token,
                               hash_password, hash_token, verify_password)
from app.models import RefreshToken, User
from app.repositories import RefreshTokenRepository, UserRepository
from app.schemas import LoginRequest, TokenResponse, UserCreate, UserOut


class AuthService:
    def __init__(self, db: Session):
        self.db = db
        self.users = UserRepository(db)
        self.tokens = RefreshTokenRepository(db)

    def register(self, data: UserCreate) -> User:
        email = data.email.lower().strip()
        if self.users.by_email(email):
            raise AppError("EMAIL_ALREADY_REGISTERED", "An account with this email already exists.", 409)
        user = self.users.add(User(full_name=data.full_name.strip(), email=email, password_hash=hash_password(data.password)))
        self.db.commit()
        log_event("user_registered", user_id=user.id)
        return user

    def login(self, data: LoginRequest) -> TokenResponse:
        user = self.users.by_email(data.email.lower().strip())
        if not user or not verify_password(data.password, user.password_hash):
            log_event("login_failure")
            raise AppError("INVALID_CREDENTIALS", "Email or password is incorrect.", 401)
        if not user.is_active:
            raise AppError("USER_DISABLED", "This account is disabled.", 403)
        response = self._issue_pair(user)
        self.db.commit()
        log_event("login_success", user_id=user.id)
        return response

    def _issue_pair(self, user: User) -> TokenResponse:
        access, access_exp = create_access_token(user.id)
        refresh, refresh_exp, _ = create_refresh_token(user.id)
        self.tokens.add(RefreshToken(user_id=user.id, token_hash=hash_token(refresh), expires_at=refresh_exp))
        return TokenResponse(access_token=access, refresh_token=refresh, expires_in=max(0, int((access_exp - datetime.now(UTC)).total_seconds())), user=UserOut.model_validate(user))

    def rotate(self, raw_token: str) -> TokenResponse:
        try:
            payload = decode_token(raw_token, "refresh")
        except jwt.PyJWTError as exc:
            raise AppError("INVALID_REFRESH_TOKEN", "Refresh token is invalid or expired.", 401) from exc
        current = self.tokens.by_hash(hash_token(raw_token))
        now = datetime.now(UTC)
        expiry = current.expires_at.replace(tzinfo=UTC) if current and current.expires_at.tzinfo is None else (current.expires_at if current else now)
        if not current or current.revoked_at or expiry <= now:
            raise AppError("REFRESH_TOKEN_REVOKED", "Refresh token is no longer valid.", 401)
        user = self.users.by_id(payload["sub"])
        if not user or not user.is_active:
            raise AppError("USER_DISABLED", "This account is unavailable.", 403)
        current.revoked_at = now
        response = self._issue_pair(user)
        replacement = self.tokens.by_hash(hash_token(response.refresh_token))
        current.replaced_by_token_id = replacement.id if replacement else None
        self.db.commit()
        return response

    def logout(self, raw_token: str) -> None:
        token = self.tokens.by_hash(hash_token(raw_token))
        if token and not token.revoked_at:
            token.revoked_at = datetime.now(UTC)
            self.db.commit()

