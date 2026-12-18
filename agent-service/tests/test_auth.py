import unittest
from datetime import datetime, timedelta, timezone

import jwt
from httpx import ASGITransport, AsyncClient

from app.core.config import settings
from app.core.security import (
    TokenValidationError,
    create_access_token,
    create_refresh_token,
    decode_token,
    hash_password,
    verify_password,
)
from app.main import app
from app.modules.auth.dependencies import get_auth_service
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
from app.modules.auth.schemas import LoginRequest, RegisterRequest
from app.modules.auth.service import AuthService
from app.modules.chat.router import get_chat_service
from app.modules.chat_threads.router import get_cservice


class FakeUserRepository:
    def __init__(self):
        self.users: list[User] = []
        self.next_id = 1

    async def get_by_id(self, user_id: int):
        return next((user for user in self.users if user.id == user_id), None)

    async def get_by_username(self, username: str):
        return next((user for user in self.users if user.username == username), None)

    async def get_by_email(self, email: str):
        return next((user for user in self.users if user.email.lower() == email.lower()), None)

    async def get_for_login(self, identifier: str):
        return next(
            (
                user
                for user in self.users
                if user.username == identifier or user.email.lower() == identifier.lower()
            ),
            None,
        )

    async def add(self, user: User):
        user.id = self.next_id
        self.next_id += 1
        self.users.append(user)


class FakeSession:
    def __init__(self):
        self.commits = 0
        self.rollbacks = 0

    async def commit(self):
        self.commits += 1

    async def rollback(self):
        self.rollbacks += 1

    async def refresh(self, _model):
        return None


class FakeChatThreadService:
    async def list_by_user(self, user_id: int):
        return []


def make_service() -> tuple[AuthService, FakeUserRepository, FakeSession]:
    session = FakeSession()
    service = AuthService(session)
    repository = FakeUserRepository()
    service.users = repository
    return service, repository, session


class SecurityTests(unittest.TestCase):
    def test_password_hash_and_verify(self):
        hashed = hash_password("123456")
        self.assertNotIn("123456", hashed)
        self.assertTrue(verify_password("123456", hashed))
        self.assertFalse(verify_password("654321", hashed))
        self.assertFalse(verify_password("123456", "not-a-valid-hash"))

    def test_access_and_refresh_tokens_are_not_interchangeable(self):
        access = create_access_token(7, "tester")
        refresh = create_refresh_token(7, "tester")

        access_payload = decode_token(access, "access")
        self.assertEqual(access_payload.user_id, 7)
        self.assertEqual(access_payload.username, "tester")
        with self.assertRaises(TokenValidationError):
            decode_token(access, "refresh")
        with self.assertRaises(TokenValidationError):
            decode_token(refresh, "access")

    def test_tampered_and_expired_tokens_are_rejected(self):
        access = create_access_token(7, "tester")
        with self.assertRaises(TokenValidationError):
            decode_token(access + "x", "access")

        expired = jwt.encode(
            {
                "sub": "7",
                "user_id": 7,
                "username": "tester",
                "type": "access",
                "exp": datetime.now(timezone.utc) - timedelta(seconds=5),
            },
            settings.auth.jwt_secret_key,
            algorithm=settings.auth.jwt_algorithm,
        )
        with self.assertRaises(TokenValidationError):
            decode_token(expired, "access")


class AuthServiceTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.service, self.repository, self.session = make_service()

    async def test_register_normalizes_fields_and_hashes_password(self):
        auth, refresh = await self.service.register(
            RegisterRequest(username="  student  ", email=" Student@Example.com ", password="123456")
        )

        user = self.repository.users[0]
        self.assertEqual(user.username, "student")
        self.assertEqual(user.email, "Student@Example.com")
        self.assertEqual(user.display_name, "student")
        self.assertEqual(user.status, "active")
        self.assertNotEqual(user.password_hash, "123456")
        self.assertTrue(verify_password("123456", user.password_hash))
        self.assertEqual(auth.user.id, user.id)
        self.assertEqual(decode_token(auth.access_token, "access").user_id, user.id)
        self.assertEqual(decode_token(refresh, "refresh").user_id, user.id)
        self.assertEqual(self.session.commits, 1)

    async def test_register_rejects_invalid_payload(self):
        invalid_payloads = [
            RegisterRequest(username="   ", email="a@example.com", password="123456"),
            RegisterRequest(username="student", email="not-an-email", password="123456"),
            RegisterRequest(username="student", email="a@example.com", password="12345"),
        ]
        for payload in invalid_payloads:
            with self.subTest(payload=payload):
                with self.assertRaises(InvalidRegisterRequestError):
                    await self.service.register(payload)
        self.assertEqual(self.repository.users, [])

    async def test_register_rejects_duplicate_username_or_email(self):
        await self.service.register(
            RegisterRequest(username="student", email="a@example.com", password="123456")
        )
        with self.assertRaises(UserExistsError):
            await self.service.register(
                RegisterRequest(username="student", email="b@example.com", password="123456")
            )
        with self.assertRaises(UserExistsError):
            await self.service.register(
                RegisterRequest(username="other", email="A@example.com", password="123456")
            )

    async def test_login_with_username_or_email(self):
        await self.service.register(
            RegisterRequest(username="student", email="a@example.com", password="123456")
        )
        by_username, _ = await self.service.login(
            LoginRequest(username="student", password="123456")
        )
        by_email, _ = await self.service.login(
            LoginRequest(username="A@EXAMPLE.COM", password="123456")
        )
        self.assertEqual(by_username.user.id, by_email.user.id)

    async def test_login_rejects_bad_credentials_and_inactive_user(self):
        await self.service.register(
            RegisterRequest(username="student", email="a@example.com", password="123456")
        )
        for payload in (
            LoginRequest(username="student", password="wrong"),
            LoginRequest(username="missing", password="123456"),
            LoginRequest(username="", password="123456"),
        ):
            with self.subTest(payload=payload):
                with self.assertRaises(InvalidCredentialsError):
                    await self.service.login(payload)

        self.repository.users[0].status = "inactive"
        with self.assertRaises(InactiveUserError):
            await self.service.login(LoginRequest(username="student", password="123456"))

    async def test_refresh_and_authenticate_tokens(self):
        auth, refresh = await self.service.register(
            RegisterRequest(username="student", email="a@example.com", password="123456")
        )
        refreshed, new_refresh = await self.service.refresh(refresh)
        user = await self.service.authenticate(refreshed.access_token)

        self.assertEqual(refreshed.user.id, auth.user.id)
        self.assertEqual(user.username, "student")
        self.assertTrue(new_refresh)
        for bad_token in (None, "invalid", auth.access_token):
            with self.subTest(bad_token=bad_token):
                with self.assertRaises(InvalidRefreshTokenError):
                    await self.service.refresh(bad_token)
        for bad_token in (None, "invalid", refresh):
            with self.subTest(bad_token=bad_token):
                with self.assertRaises(UnauthorizedError):
                    await self.service.authenticate(bad_token)

    async def test_refresh_rejects_deleted_or_inactive_user(self):
        _, refresh = await self.service.register(
            RegisterRequest(username="student", email="a@example.com", password="123456")
        )
        self.repository.users[0].status = "inactive"
        with self.assertRaises(InactiveUserError):
            await self.service.refresh(refresh)
        self.repository.users.clear()
        with self.assertRaises(UserNotFoundError):
            await self.service.refresh(refresh)


class AuthRouterTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.service, self.repository, self.session = make_service()
        self.previous_overrides = dict(app.dependency_overrides)
        app.dependency_overrides[get_auth_service] = lambda: self.service
        app.dependency_overrides[get_cservice] = lambda: FakeChatThreadService()
        app.dependency_overrides[get_chat_service] = lambda: object()
        self.client = AsyncClient(transport=ASGITransport(app=app), base_url="http://testserver")

    async def asyncTearDown(self):
        await self.client.aclose()
        app.dependency_overrides.clear()
        app.dependency_overrides.update(self.previous_overrides)

    async def register(self):
        return await self.client.post(
            "/api/v1/auth/register",
            json={"username": "student", "email": "student@example.com", "password": "123456"},
        )

    async def test_register_login_refresh_logout_flow(self):
        register_response = await self.register()
        self.assertEqual(register_response.status_code, 200)
        register_body = register_response.json()
        self.assertEqual(register_body["token_type"], "Bearer")
        self.assertEqual(register_body["user"]["username"], "student")
        self.assertNotIn("password", register_body)
        self.assertIn("HttpOnly", register_response.headers["set-cookie"])
        self.assertIn("Path=/api/v1/auth", register_response.headers["set-cookie"])
        refresh_token = register_response.cookies.get("refresh_token")
        self.assertTrue(refresh_token)

        login_response = await self.client.post(
            "/api/v1/auth/login",
            json={"username": "student@example.com", "password": "123456"},
        )
        self.assertEqual(login_response.status_code, 200)
        self.assertEqual(login_response.json()["user"]["email"], "student@example.com")

        refresh_response = await self.client.post(
            "/api/v1/auth/refresh",
            headers={"Cookie": f"refresh_token={refresh_token}"},
        )
        self.assertEqual(refresh_response.status_code, 200)
        self.assertIn("access_token", refresh_response.json())
        self.assertTrue(refresh_response.cookies.get("refresh_token"))

        logout_response = await self.client.post("/api/v1/auth/logout")
        self.assertEqual(logout_response.status_code, 200)
        self.assertEqual(logout_response.json(), {"ok": True})
        self.assertIn("Max-Age=0", logout_response.headers["set-cookie"])

    async def test_auth_error_contract(self):
        response = await self.client.post(
            "/api/v1/auth/register",
            json={"username": "", "email": "bad", "password": "1"},
        )
        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.json()["code"], "INVALID_REGISTER_REQUEST")

        await self.register()
        duplicate = await self.register()
        self.assertEqual(duplicate.status_code, 409)
        self.assertEqual(duplicate.json()["code"], "USER_EXISTS")

        bad_login = await self.client.post(
            "/api/v1/auth/login",
            json={"username": "student", "password": "wrong"},
        )
        self.assertEqual(bad_login.status_code, 400)
        self.assertEqual(bad_login.json()["code"], "INVALID_CREDENTIALS")

        self.client.cookies.clear()
        missing_cookie = await self.client.post("/api/v1/auth/refresh")
        self.assertEqual(missing_cookie.status_code, 401)
        self.assertEqual(missing_cookie.json()["code"], "INVALID_REFRESH_TOKEN")

    async def test_protected_chat_routes_require_bearer_token(self):
        for path in ("/api/v1/chat-threads", "/api/v1/chat-threads/missing/messages"):
            response = await self.client.get(path)
            self.assertEqual(response.status_code, 401, path)
            self.assertEqual(response.json()["code"], "UNAUTHORIZED")

        old_header = await self.client.get("/api/v1/chat-threads", headers={"x-user-id": "1"})
        self.assertEqual(old_header.status_code, 401)

        no_token_chat = await self.client.post(
            "/api/v1/chat",
            json={"thread_id": "00000000-0000-0000-0000-000000000001", "message": "你好"},
        )
        self.assertEqual(no_token_chat.status_code, 401)

        register_response = await self.register()
        access_token = register_response.json()["access_token"]
        refresh_token = register_response.cookies.get("refresh_token")
        ok = await self.client.get(
            "/api/v1/chat-threads",
            headers={"Authorization": f"Bearer {access_token}"},
        )
        self.assertEqual(ok.status_code, 200)
        self.assertEqual(ok.json(), [])

        refresh_as_access = await self.client.get(
            "/api/v1/chat-threads",
            headers={"Authorization": f"Bearer {refresh_token}"},
        )
        self.assertEqual(refresh_as_access.status_code, 401)

    async def test_openapi_declares_bearer_and_removes_x_user_id(self):
        schema = app.openapi()
        for path in (
            "/api/v1/chat-threads",
            "/api/v1/chat-threads/{thread_id}",
            "/api/v1/chat-threads/{thread_id}/messages",
            "/api/v1/chat",
        ):
            for operation in schema["paths"][path].values():
                parameter_names = [item["name"] for item in operation.get("parameters", [])]
                self.assertNotIn("x-user-id", parameter_names)
                self.assertTrue(operation.get("security"), path)


if __name__ == "__main__":
    unittest.main()
