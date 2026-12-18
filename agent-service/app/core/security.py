from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Literal

import jwt
from pwdlib import PasswordHash

from app.core.config import settings


_password_hash = PasswordHash.recommended()

TokenType = Literal["access", "refresh"]


class TokenValidationError(ValueError):
    """JWT 无法通过校验。"""


@dataclass(frozen=True)
class TokenPayload:
    user_id: int
    username: str | None
    token_type: TokenType


def hash_password(password: str) -> str:
    return _password_hash.hash(password)


def verify_password(password: str, password_hash: str) -> bool:
    try:
        return _password_hash.verify(password, password_hash)
    except Exception:
        # 数据库中的历史占位哈希或损坏哈希按凭证错误处理。
        return False


def create_access_token(user_id: int, username: str) -> str:
    return _create_token(user_id, username, "access", settings.auth.access_token_expire_minutes * 60)


def create_refresh_token(user_id: int, username: str) -> str:
    return _create_token(
        user_id,
        username,
        "refresh",
        settings.auth.refresh_token_expire_days * 24 * 60 * 60,
    )


def decode_token(token: str, expected_type: TokenType) -> TokenPayload:
    try:
        payload = jwt.decode(
            token,
            settings.auth.jwt_secret_key,
            algorithms=[settings.auth.jwt_algorithm],
            options={"require": ["exp", "sub", "type"]},
        )
    except jwt.ExpiredSignatureError as exc:
        raise TokenValidationError("Token expired") from exc
    except jwt.InvalidTokenError as exc:
        raise TokenValidationError("Invalid token") from exc

    if payload.get("type") != expected_type:
        raise TokenValidationError("Unexpected token type")

    raw_user_id = payload.get("user_id", payload.get("sub"))
    try:
        user_id = int(raw_user_id)
    except (TypeError, ValueError) as exc:
        raise TokenValidationError("Invalid token subject") from exc
    if user_id <= 0:
        raise TokenValidationError("Invalid token subject")

    username = payload.get("username")
    return TokenPayload(
        user_id=user_id,
        username=username if isinstance(username, str) else None,
        token_type=expected_type,
    )


def _create_token(user_id: int, username: str, token_type: TokenType, expires_in: int) -> str:
    now = datetime.now(timezone.utc)
    payload = {
        "sub": str(user_id),
        "user_id": user_id,
        "username": username,
        "type": token_type,
        "iat": now,
        "exp": now + timedelta(seconds=expires_in),
    }
    return jwt.encode(
        payload,
        settings.auth.jwt_secret_key,
        algorithm=settings.auth.jwt_algorithm,
    )
