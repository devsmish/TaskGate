import uuid
from datetime import UTC, datetime, timedelta

import jwt
from httpx import ASGITransport, AsyncClient

from app.api.v1.auth import get_token_service
from app.core.config import get_settings
from app.core.deps import get_user_repository
from app.core.security import create_access_token, create_refresh_token
from app.main import app
from app.services.auth_service import AuthService
from app.services.token_service import TokenService
from app.tests.fakes import FakeRedis, FakeUserRepository

settings = get_settings()


def _foreign_refresh_token(subject: str) -> str:
    """Looks like one of our refresh tokens but is signed with another secret."""
    payload = {
        "sub": subject,
        "type": "refresh",
        "jti": str(uuid.uuid4()),
        "iat": datetime.now(UTC),
        "exp": datetime.now(UTC) + timedelta(days=1),
    }
    return jwt.encode(
        payload, "a-different-secret-key-for-testing-12345", algorithm=settings.jwt_algorithm
    )


async def _setup():
    """Registers alice and bob and wires the fake repository/Redis into the app."""
    repository = FakeUserRepository()
    auth = AuthService(repository)
    alice = await auth.register_user(email="alice@example.com", password="supersecret")
    bob = await auth.register_user(email="bob@example.com", password="supersecret")
    token_service = TokenService(repository, FakeRedis())
    app.dependency_overrides[get_user_repository] = lambda: repository
    app.dependency_overrides[get_token_service] = lambda: token_service
    return alice, bob


async def _post(path: str, refresh_token: str, *, access_token: str | None = None):
    headers = {"Authorization": f"Bearer {access_token}"} if access_token else {}
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        return await client.post(path, json={"refresh_token": refresh_token}, headers=headers)


async def test_logout_then_refresh_with_same_token_returns_401() -> None:
    alice, _ = await _setup()
    refresh = create_refresh_token(subject=str(alice.id))
    access = create_access_token(subject=str(alice.id))
    try:
        logout_response = await _post("/api/v1/auth/logout", refresh, access_token=access)
        refresh_response = await _post("/api/v1/auth/refresh", refresh)
    finally:
        app.dependency_overrides.clear()

    assert logout_response.status_code == 204
    assert refresh_response.status_code == 401


async def test_logout_twice_is_idempotent() -> None:
    alice, _ = await _setup()
    refresh = create_refresh_token(subject=str(alice.id))
    access = create_access_token(subject=str(alice.id))
    try:
        first = await _post("/api/v1/auth/logout", refresh, access_token=access)
        second = await _post("/api/v1/auth/logout", refresh, access_token=access)
    finally:
        app.dependency_overrides.clear()

    assert first.status_code == 204
    assert second.status_code == 204


async def test_logout_without_access_token_returns_401_and_revokes_nothing() -> None:
    alice, _ = await _setup()
    refresh = create_refresh_token(subject=str(alice.id))
    try:
        response = await _post("/api/v1/auth/logout", refresh)
        still_works = await _post("/api/v1/auth/refresh", refresh)
    finally:
        app.dependency_overrides.clear()

    assert response.status_code == 401
    assert still_works.status_code == 200


async def test_logout_with_another_users_refresh_token_returns_403_and_revokes_nothing() -> None:
    alice, bob = await _setup()
    bobs_refresh = create_refresh_token(subject=str(bob.id))
    alices_access = create_access_token(subject=str(alice.id))
    try:
        response = await _post("/api/v1/auth/logout", bobs_refresh, access_token=alices_access)
        bobs_token_still_works = await _post("/api/v1/auth/refresh", bobs_refresh)
    finally:
        app.dependency_overrides.clear()

    assert response.status_code == 403
    assert bobs_token_still_works.status_code == 200


async def test_logout_rejects_token_signed_by_someone_else() -> None:
    alice, _ = await _setup()
    access = create_access_token(subject=str(alice.id))
    try:
        response = await _post(
            "/api/v1/auth/logout", _foreign_refresh_token(str(alice.id)), access_token=access
        )
    finally:
        app.dependency_overrides.clear()

    assert response.status_code == 400


async def test_logout_rejects_access_token_in_body() -> None:
    alice, _ = await _setup()
    access = create_access_token(subject=str(alice.id))
    try:
        response = await _post("/api/v1/auth/logout", access, access_token=access)
    finally:
        app.dependency_overrides.clear()

    assert response.status_code == 400


async def test_logout_requires_refresh_token_field() -> None:
    alice, _ = await _setup()
    access = create_access_token(subject=str(alice.id))
    try:
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            response = await client.post(
                "/api/v1/auth/logout",
                json={},
                headers={"Authorization": f"Bearer {access}"},
            )
    finally:
        app.dependency_overrides.clear()

    assert response.status_code == 422


def test_logout_error_responses_are_documented_in_openapi() -> None:
    responses = app.openapi()["paths"]["/api/v1/auth/logout"]["post"]["responses"]

    assert {"204", "400", "401", "403", "422"} <= set(responses)
