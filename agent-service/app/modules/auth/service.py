from sqlalchemy.exc import IntegrityError

from app.core.security import (
    TokenValidationError,
    create_access_token,
    create_refresh_token,
    decode_token,
    hash_password,
    verify_password,
)
from app.modules.auth.exceptions import (
    InactiveUserError,
    InvalidCredentialsError,
    InvalidRefreshTokenError,
    InvalidRegisterRequestError,
    UnauthorizedError,
    UserExistsError,
    UserNotFoundError,
)
from app.modules.auth.models import User
from app.modules.auth.repository import UserRepository
from app.modules.auth.schemas import AuthResponse, LoginRequest, RegisterRequest, UserResponse


class AuthService:
    def __init__(self, session):
        self.session = session
        self.users = UserRepository(session)

    async def register(self, data: RegisterRequest) -> tuple[AuthResponse, str]:
        username = data.username.strip()
        email = data.email.strip()
        password = data.password

        if (
            not username
            or len(username) > 80
            or not email
            or len(email) > 160
            or "@" not in email
            or email.startswith("@")
            or email.endswith("@")
            or len(password) < 6
            or len(password) > 128
        ):
            raise InvalidRegisterRequestError

        if await self.users.get_by_username(username) is not None:
            raise UserExistsError
        if await self.users.get_by_email(email) is not None:
            raise UserExistsError

        user = User(
            username=username,
            email=email,
            password_hash=hash_password(password),
            display_name=username,
            status="active",
        )
        try:
            await self.users.add(user)
            await self.session.commit()
            await self.session.refresh(user)
        except IntegrityError as exc:
            await self.session.rollback()
            raise UserExistsError from exc

        return self._issue_tokens(user)

    async def login(self, data: LoginRequest) -> tuple[AuthResponse, str]:
        identifier = data.username.strip()
        if not identifier or not data.password:
            raise InvalidCredentialsError

        user = await self.users.get_for_login(identifier)
        if user is None or not verify_password(data.password, user.password_hash):
            raise InvalidCredentialsError
        if user.status != "active":
            raise InactiveUserError

        return self._issue_tokens(user)

    async def refresh(self, refresh_token: str | None) -> tuple[AuthResponse, str]:
        if not refresh_token:
            raise InvalidRefreshTokenError
        try:
            payload = decode_token(refresh_token, "refresh")
        except TokenValidationError as exc:
            raise InvalidRefreshTokenError from exc

        user = await self.users.get_by_id(payload.user_id)
        if user is None:
            raise UserNotFoundError
        if user.status != "active":
            raise InactiveUserError

        return self._issue_tokens(user)

    async def authenticate(self, access_token: str | None) -> User:
        if not access_token:
            raise UnauthorizedError
        try:
            payload = decode_token(access_token, "access")
        except TokenValidationError as exc:
            raise UnauthorizedError from exc

        user = await self.users.get_by_id(payload.user_id)
        if user is None or user.status != "active":
            raise UnauthorizedError
        return user

    @staticmethod
    def _issue_tokens(user: User) -> tuple[AuthResponse, str]:
        access_token = create_access_token(user.id, user.username)
        refresh_token = create_refresh_token(user.id, user.username)
        response = AuthResponse(
            access_token=access_token,
            user=UserResponse.model_validate(user),
        )
        return response, refresh_token
