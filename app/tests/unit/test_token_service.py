import uuid
from datetime import UTC, datetime, timedelta

import jwt
import pytest

from app.core.config import get_settings
from app.core.security import create_access_token, create_refresh_token, decode_token
from app.services.auth_service import AuthService
from app.services.token_service import (
    InvalidRefreshTokenError,
    TokenOwnerMismatchError,
    TokenService,
)
from app.tests.fakes import FakeRedis, FakeUserRepository

settings = get_settings()


def _expired_refresh_token(subject: str) -> str:
    payload = {
        "sub": subject,
        "type": "refresh",
        "jti": str(uuid.uuid4()),
        "iat": datetime.now(UTC) - timedelta(days=2),
        "exp": datetime.now(UTC) - timedelta(days=1),
    }
    return jwt.encode(payload, settings.jwt_secret_key, algorithm=settings.jwt_algorithm)


async def _setup():
    repository = FakeUserRepository()
    user = await AuthService(repository).register_user(
        email="alice@example.com", password="supersecret"
    )
    redis = FakeRedis()
    return TokenService(repository, redis), redis, user


async def test_refresh_success() -> None:
    service, _, user = await _setup()
    old_token = create_refresh_token(subject=str(user.id))

    new_access, new_refresh = await service.refresh(old_token)

    assert decode_token(new_access)["type"] == "access"
    assert decode_token(new_refresh)["type"] == "refresh"
    assert decode_token(new_refresh)["sub"] == str(user.id)
    assert decode_token(new_refresh)["jti"] != decode_token(old_token)["jti"]


async def test_refresh_blacklists_old_token_until_it_would_expire() -> None:
    service, redis, user = await _setup()
    old_token = create_refresh_token(subject=str(user.id))

    await service.refresh(old_token)

    key = f"blacklist:{decode_token(old_token)['jti']}"
    assert key in redis.store
    assert 0 < redis.expirations[key] <= settings.refresh_token_expire_days * 24 * 3600


async def test_refresh_rejects_reused_token() -> None:
    service, _, user = await _setup()
    old_token = create_refresh_token(subject=str(user.id))
    await service.refresh(old_token)

    with pytest.raises(InvalidRefreshTokenError):
        await service.refresh(old_token)


async def test_refresh_rejects_access_token() -> None:
    service, _, user = await _setup()

    with pytest.raises(InvalidRefreshTokenError):
        await service.refresh(create_access_token(subject=str(user.id)))


async def test_refresh_rejects_tampered_token() -> None:
    service, _, user = await _setup()

    with pytest.raises(InvalidRefreshTokenError):
        await service.refresh(create_refresh_token(subject=str(user.id)) + "tampered")


async def test_refresh_rejects_expired_token() -> None:
    service, _, user = await _setup()

    with pytest.raises(InvalidRefreshTokenError):
        await service.refresh(_expired_refresh_token(str(user.id)))


async def test_refresh_rejects_unknown_user() -> None:
    service, _, _ = await _setup()

    with pytest.raises(InvalidRefreshTokenError):
        await service.refresh(create_refresh_token(subject=str(uuid.uuid4())))


async def test_refresh_rejects_inactive_user() -> None:
    service, _, user = await _setup()
    user.is_active = False

    with pytest.raises(InvalidRefreshTokenError):
        await service.refresh(create_refresh_token(subject=str(user.id)))


async def test_logout_blacklists_token_so_refresh_fails() -> None:
    service, redis, user = await _setup()
    token = create_refresh_token(subject=str(user.id))

    await service.logout(token, user_id=user.id)

    key = f"blacklist:{decode_token(token)['jti']}"
    assert 0 < redis.expirations[key] <= settings.refresh_token_expire_days * 24 * 3600
    with pytest.raises(InvalidRefreshTokenError):
        await service.refresh(token)


async def test_logout_is_idempotent() -> None:
    service, _, user = await _setup()
    token = create_refresh_token(subject=str(user.id))

    await service.logout(token, user_id=user.id)
    await service.logout(token, user_id=user.id)  # must not raise


async def test_logout_with_already_rotated_token_does_not_fail() -> None:
    service, _, user = await _setup()
    token = create_refresh_token(subject=str(user.id))
    await service.refresh(token)  # rotation has already blacklisted it

    await service.logout(token, user_id=user.id)  # must not raise


async def test_logout_does_not_invalidate_other_sessions() -> None:
    service, _, user = await _setup()
    this_device = create_refresh_token(subject=str(user.id))
    other_device = create_refresh_token(subject=str(user.id))

    await service.logout(this_device, user_id=user.id)

    await service.refresh(other_device)  # still works


async def test_logout_rejects_token_of_another_user_and_revokes_nothing() -> None:
    service, redis, user = await _setup()
    token_of_someone_else = create_refresh_token(subject=str(uuid.uuid4()))

    with pytest.raises(TokenOwnerMismatchError):
        await service.logout(token_of_someone_else, user_id=user.id)

    assert redis.store == {}


async def test_logout_rejects_access_token() -> None:
    service, _, user = await _setup()

    with pytest.raises(InvalidRefreshTokenError):
        await service.logout(create_access_token(subject=str(user.id)), user_id=user.id)


async def test_logout_rejects_tampered_token() -> None:
    service, _, user = await _setup()
    token = create_refresh_token(subject=str(user.id)) + "tampered"

    with pytest.raises(InvalidRefreshTokenError):
        await service.logout(token, user_id=user.id)


async def test_logout_rejects_expired_token() -> None:
    service, _, user = await _setup()

    with pytest.raises(InvalidRefreshTokenError):
        await service.logout(_expired_refresh_token(str(user.id)), user_id=user.id)
