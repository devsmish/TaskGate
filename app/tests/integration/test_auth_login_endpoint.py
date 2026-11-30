from httpx import ASGITransport, AsyncClient

from app.api.v1.auth import get_auth_service
from app.core.security import decode_token
from app.main import app
from app.services.auth_service import AuthService
from app.tests.fakes import FakeUserRepository


async def test_login_endpoint_success() -> None:
    repository = FakeUserRepository()
    service = AuthService(repository)
    await service.register_user(email="dave@example.com", password="supersecret")

    app.dependency_overrides[get_auth_service] = lambda: service
    try:
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            response = await client.post(
                "/api/v1/auth/login",
                json={"email": "dave@example.com", "password": "supersecret"},
            )
    finally:
        app.dependency_overrides.clear()

    assert response.status_code == 200
    body = response.json()
    assert body["token_type"] == "bearer"
    assert decode_token(body["access_token"])["type"] == "access"
    assert decode_token(body["refresh_token"])["type"] == "refresh"


async def test_login_endpoint_wrong_password_returns_401() -> None:
    repository = FakeUserRepository()
    service = AuthService(repository)
    await service.register_user(email="dave@example.com", password="supersecret")

    app.dependency_overrides[get_auth_service] = lambda: service
    try:
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            response = await client.post(
                "/api/v1/auth/login",
                json={"email": "dave@example.com", "password": "wrong-password"},
            )
    finally:
        app.dependency_overrides.clear()

    assert response.status_code == 401


async def test_login_endpoint_unknown_email_returns_401() -> None:
    app.dependency_overrides[get_auth_service] = lambda: AuthService(FakeUserRepository())
    try:
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            response = await client.post(
                "/api/v1/auth/login",
                json={"email": "ghost@example.com", "password": "whatever"},
            )
    finally:
        app.dependency_overrides.clear()

    assert response.status_code == 401
