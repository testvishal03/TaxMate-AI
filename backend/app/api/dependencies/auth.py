import jwt
from fastapi import Depends
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.exceptions import AppError
from app.core.security import decode_token
from app.models import User

bearer = HTTPBearer(auto_error=False)


def current_user(credentials: HTTPAuthorizationCredentials | None = Depends(bearer), db: Session = Depends(get_db)) -> User:
    if not credentials:
        raise AppError("AUTHENTICATION_REQUIRED", "Sign in to continue.", 401)
    try:
        payload = decode_token(credentials.credentials, "access")
    except jwt.PyJWTError as exc:
        raise AppError("INVALID_ACCESS_TOKEN", "Access token is invalid or expired.", 401) from exc
    user = db.get(User, payload["sub"])
    if not user: raise AppError("INVALID_ACCESS_TOKEN", "Access token is invalid.", 401)
    if not user.is_active: raise AppError("USER_DISABLED", "This account is disabled.", 403)
    return user

