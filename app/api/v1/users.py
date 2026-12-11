from fastapi import APIRouter, Depends, status

from app.core.deps import get_current_user, get_user_repository
from app.models.user import User
from app.repositories.user_repository import UserRepository
from app.schemas.user import UserRead, UserUpdate

router = APIRouter(prefix="/users", tags=["users"])

_UNAUTHORIZED = {"description": "Missing, invalid or expired access token"}


@router.get(
    "/me",
    response_model=UserRead,
    responses={status.HTTP_401_UNAUTHORIZED: _UNAUTHORIZED},
)
async def get_me(current_user: User = Depends(get_current_user)) -> User:
    return current_user


@router.patch(
    "/me",
    response_model=UserRead,
    responses={status.HTTP_401_UNAUTHORIZED: _UNAUTHORIZED},
)
async def update_me(
    payload: UserUpdate,
    current_user: User = Depends(get_current_user),
    repository: UserRepository = Depends(get_user_repository),
) -> User:
    updates = payload.model_dump(exclude_unset=True)
    return await repository.update(current_user, **updates)
