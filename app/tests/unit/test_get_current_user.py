import uuid
from datetime import UTC, datetime, timedelta

import jwt
import pytest
from fastapi import HTTPException
from fastapi.security import HTTPAuthorizationCredentials

from app.core.config import get_settings
from app.core.deps import get_current_user
from app.core.security import create_access_token, create_refresh_token
from app.services.auth_service import AuthService
from app.tests.fakes import FakeUserRepository

settings = get_settings()


def _credentials(token: str) -> HTTPAuthorizationCredentials:
    return HTTPAuthorizationCredentials(scheme="Bearer", credentials=token)


def _expired_access_token(subject: str) -> str:
    payload = {
        "sub": subject,
        "type": "access",
        "jti": str(uuid.uuid4()),
        "iat": datetime.now(UTC) - timedelta(minutes=10),
        "exp": datetime.now(UTC) - timedelta(minutes=1),
    }
    return jwt.encode(payload, settings.jwt_secret_key, algorithm=settings.jwt_algorithm)


async def _register(repository: FakeUserRepository):
    service = AuthService(repository)
    return await service.register_user(email="alice@example.com", password="supersecret")


async def test_get_current_user_success() -> None:
    repository = FakeUserRepository()
    registered = await _register(repository)
    token = create_access_token(subject=str(registered.id))

    user = await get_current_user(credentials=_credentials(token), repository=repository)

    assert user.id == registered.id


async def test_get_current_user_rejects_missing_credentials() -> None:
    with pytest.raises(HTTPException) as exc_info:
        await get_current_user(credentials=None, repository=FakeUserRepository())

    assert exc_info.value.status_code == 401


async def test_get_current_user_rejects_tampered_token() -> None:
    token = create_access_token(subject="does-not-matter") + "tampered"

    with pytest.raises(HTTPException) as exc_info:
        await get_current_user(credentials=_credentials(token), repository=FakeUserRepository())

    assert exc_info.value.status_code == 401


async def test_get_current_user_rejects_expired_token() -> None:
    repository = FakeUserRepository()
    registered = await _register(repository)
    token = _expired_access_token(str(registered.id))

    with pytest.raises(HTTPException) as exc_info:
        await get_current_user(credentials=_credentials(token), repository=repository)

    assert exc_info.value.status_code == 401


async def test_get_current_user_rejects_refresh_token() -> None:
    repository = FakeUserRepository()
    registered = await _register(repository)
    token = create_refresh_token(subject=str(registered.id))

    with pytest.raises(HTTPException) as exc_info:
        await get_current_user(credentials=_credentials(token), repository=repository)

    assert exc_info.value.status_code == 401


async def test_get_current_user_rejects_unknown_user() -> None:
    token = create_access_token(subject=str(uuid.uuid4()))

    with pytest.raises(HTTPException) as exc_info:
        await get_current_user(credentials=_credentials(token), repository=FakeUserRepository())

    assert exc_info.value.status_code == 401


async def test_get_current_user_rejects_inactive_user() -> None:
    repository = FakeUserRepository()
    registered = await _register(repository)
    registered.is_active = False
    token = create_access_token(subject=str(registered.id))

    with pytest.raises(HTTPException) as exc_info:
        await get_current_user(credentials=_credentials(token), repository=repository)

    assert exc_info.value.status_code == 401
