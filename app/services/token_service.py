from datetime import UTC, datetime
from uuid import UUID

import jwt
from redis.asyncio import Redis

from app.core.security import create_access_token, create_refresh_token, decode_token
from app.repositories.user_repository import UserRepository


class InvalidRefreshTokenError(Exception):
    """The refresh token is invalid, expired, of the wrong type, or already used."""


class TokenOwnerMismatchError(Exception):
    """The refresh token is valid but was issued to a different user."""


def _decode_refresh_token(token: str) -> dict:
    """Decode and validate a refresh token. Shared by refresh and logout."""
    try:
        payload = decode_token(token)
    except jwt.InvalidTokenError as exc:  # bad signature, expired, malformed
        raise InvalidRefreshTokenError() from exc

    if payload.get("type") != "refresh" or "jti" not in payload:
        raise InvalidRefreshTokenError()

    return payload


class TokenService:
    def __init__(self, repository: UserRepository, redis: Redis) -> None:
        self.repository = repository
        self.redis = redis

    async def _blacklist(self, payload: dict) -> bool:
        """Blacklist the token's jti until the token would have expired anyway.

        Returns True if it was newly blacklisted, False if it was already there.
        SET ... NX is atomic, so two concurrent requests carrying the same token
        can't both succeed (a separate "exists" check followed by "set" could).
        """
        key = f"blacklist:{payload['jti']}"
        ttl_seconds = max(payload["exp"] - int(datetime.now(UTC).timestamp()), 1)
        return bool(await self.redis.set(key, "1", ex=ttl_seconds, nx=True))

    async def refresh(self, refresh_token: str) -> tuple[str, str]:
        payload = _decode_refresh_token(refresh_token)

        try:
            user_id = UUID(payload.get("sub", ""))
        except ValueError as exc:
            raise InvalidRefreshTokenError() from exc

        user = await self.repository.get_by_id(user_id)
        if user is None or not user.is_active:
            raise InvalidRefreshTokenError()

        # Rotation: from now on the old refresh token is spent, even though it
        # hasn't expired yet. If it was already spent, reject.
        if not await self._blacklist(payload):
            raise InvalidRefreshTokenError()

        return (
            create_access_token(subject=str(user.id)),
            create_refresh_token(subject=str(user.id)),
        )

    async def logout(self, refresh_token: str, *, user_id: UUID) -> None:
        payload = _decode_refresh_token(refresh_token)
        if payload.get("sub") != str(user_id):
            raise TokenOwnerMismatchError()
        # Idempotent: if the token is already blacklisted (logged out twice, or
        # already rotated by /refresh) there is nothing left to do.
        await self._blacklist(payload)
