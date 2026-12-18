from fastapi import APIRouter, Depends, Request, Response

from app.core.config import settings
from app.modules.auth.dependencies import get_auth_service
from app.modules.auth.schemas import (
    AuthResponse,
    LoginRequest,
    LogoutResponse,
    RegisterRequest,
)
from app.modules.auth.service import AuthService


router = APIRouter(prefix="/api/v1/auth", tags=["认证接口"])

REFRESH_COOKIE_NAME = "refresh_token"
REFRESH_COOKIE_PATH = "/api/v1/auth"


def _set_refresh_cookie(response: Response, refresh_token: str) -> None:
    response.set_cookie(
        key=REFRESH_COOKIE_NAME,
        value=refresh_token,
        max_age=settings.auth.refresh_token_expire_days * 24 * 60 * 60,
        httponly=True,
        secure=not settings.app.debug,
        samesite="lax",
        path=REFRESH_COOKIE_PATH,
    )


def _clear_refresh_cookie(response: Response) -> None:
    response.delete_cookie(
        key=REFRESH_COOKIE_NAME,
        path=REFRESH_COOKIE_PATH,
        httponly=True,
        secure=not settings.app.debug,
        samesite="lax",
    )


@router.post("/register", response_model=AuthResponse, summary="用户注册")
async def register(
    payload: RegisterRequest,
    response: Response,
    service: AuthService = Depends(get_auth_service),
) -> AuthResponse:
    auth, refresh_token = await service.register(payload)
    _set_refresh_cookie(response, refresh_token)
    return auth


@router.post("/login", response_model=AuthResponse, summary="用户登录")
async def login(
    payload: LoginRequest,
    response: Response,
    service: AuthService = Depends(get_auth_service),
) -> AuthResponse:
    auth, refresh_token = await service.login(payload)
    _set_refresh_cookie(response, refresh_token)
    return auth


@router.post("/refresh", response_model=AuthResponse, summary="刷新访问令牌")
async def refresh(
    request: Request,
    response: Response,
    service: AuthService = Depends(get_auth_service),
) -> AuthResponse:
    auth, refresh_token = await service.refresh(request.cookies.get(REFRESH_COOKIE_NAME))
    _set_refresh_cookie(response, refresh_token)
    return auth


@router.post("/logout", response_model=LogoutResponse, summary="退出登录")
async def logout(response: Response) -> LogoutResponse:
    _clear_refresh_cookie(response)
    return LogoutResponse(ok=True)
