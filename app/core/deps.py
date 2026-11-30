from uuid import UUID

import jwt
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import decode_token
from app.db.session import get_db
from app.models.user import User
from app.repositories.user_repository import UserRepository

# auto_error=False so we decide what to return when the header is missing.
# By default FastAPI answers 403 for a missing header but 401 for an invalid
# token - two unrelated errors from an API client's point of view. We want a
# uniform 401 for every authentication failure.
bearer_scheme = HTTPBearer(auto_error=False)


def get_user_repository(db: AsyncSession = Depends(get_db)) -> UserRepository:
    return UserRepository(db)


async def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    repository: UserRepository = Depends(get_user_repository),
) -> User:
    unauthorized = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Not authenticated",
        headers={"WWW-Authenticate": "Bearer"},
    )

    if credentials is None:
        raise unauthorized

    try:
        payload = decode_token(credentials.credentials)
    except jwt.InvalidTokenError as exc:  # bad signature, expired, malformed
        raise unauthorized from exc

    # A refresh token must not be accepted as an access token
    if payload.get("type") != "access":
        raise unauthorized

    try:
        user_id = UUID(payload.get("sub", ""))
    except ValueError as exc:
        raise unauthorized from exc

    user = await repository.get_by_id(user_id)
    if user is None or not user.is_active:
        raise unauthorized

    return user
