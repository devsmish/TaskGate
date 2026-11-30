from httpx import ASGITransport, AsyncClient

from app.core.deps import get_user_repository
from app.core.security import create_access_token, create_refresh_token
from app.main import app
from app.services.auth_service import AuthService
from app.tests.fakes import FakeUserRepository


async def test_get_me_success() -> None:
    repository = FakeUserRepository()
    service = AuthService(repository)
    user = await service.register_user(
        email="erin@example.com", password="supersecret", first_name="Erin"
    )
    token = create_access_token(subject=str(user.id))

    app.dependency_overrides[get_user_repository] = lambda: repository
    try:
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            response = await client.get(
                "/api/v1/users/me",
                headers={"Authorization": f"Bearer {token}"},
            )
    finally:
        app.dependency_overrides.clear()

    assert response.status_code == 200
    body = response.json()
    assert body["email"] == "erin@example.com"
    assert "hashed_password" not in body


async def test_get_me_without_token_returns_401() -> None:
    app.dependency_overrides[get_user_repository] = lambda: FakeUserRepository()
    try:
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            response = await client.get("/api/v1/users/me")
    finally:
        app.dependency_overrides.clear()

    assert response.status_code == 401


async def test_get_me_with_refresh_token_returns_401() -> None:
    repository = FakeUserRepository()
    service = AuthService(repository)
    user = await service.register_user(email="erin@example.com", password="supersecret")
    refresh_token = create_refresh_token(subject=str(user.id))

    app.dependency_overrides[get_user_repository] = lambda: repository
    try:
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            response = await client.get(
                "/api/v1/users/me",
                headers={"Authorization": f"Bearer {refresh_token}"},
            )
    finally:
        app.dependency_overrides.clear()

    assert response.status_code == 401
