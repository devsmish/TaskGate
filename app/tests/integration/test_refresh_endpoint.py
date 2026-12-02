from httpx import ASGITransport, AsyncClient

from app.api.v1.auth import get_token_service
from app.core.security import create_access_token, create_refresh_token, decode_token
from app.main import app
from app.services.auth_service import AuthService
from app.services.token_service import TokenService
from app.tests.fakes import FakeRedis, FakeUserRepository


async def _client_with_user():
    repository = FakeUserRepository()
    user = await AuthService(repository).register_user(
        email="alice@example.com", password="supersecret"
    )
    service = TokenService(repository, FakeRedis())
    app.dependency_overrides[get_token_service] = lambda: service
    return user


async def _post_refresh(token: str):
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        return await client.post("/api/v1/auth/refresh", json={"refresh_token": token})


async def test_refresh_endpoint_success() -> None:
    user = await _client_with_user()
    old_token = create_refresh_token(subject=str(user.id))
    try:
        response = await _post_refresh(old_token)
    finally:
        app.dependency_overrides.clear()

    assert response.status_code == 200
    body = response.json()
    assert decode_token(body["access_token"])["type"] == "access"
    assert decode_token(body["refresh_token"])["jti"] != decode_token(old_token)["jti"]


async def test_refresh_endpoint_rejects_reused_token() -> None:
    user = await _client_with_user()
    old_token = create_refresh_token(subject=str(user.id))
    try:
        first = await _post_refresh(old_token)
        second = await _post_refresh(old_token)
    finally:
        app.dependency_overrides.clear()

    assert first.status_code == 200
    assert second.status_code == 401


async def test_refresh_endpoint_rejects_access_token() -> None:
    user = await _client_with_user()
    try:
        response = await _post_refresh(create_access_token(subject=str(user.id)))
    finally:
        app.dependency_overrides.clear()

    assert response.status_code == 401


async def test_refresh_endpoint_requires_refresh_token_field() -> None:
    await _client_with_user()
    try:
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            response = await client.post("/api/v1/auth/refresh", json={})
    finally:
        app.dependency_overrides.clear()

    assert response.status_code == 422
