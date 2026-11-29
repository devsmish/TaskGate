import pytest

from app.services.auth_service import AuthService, InvalidCredentialsError
from app.tests.fakes import FakeUserRepository


async def test_authenticate_success() -> None:
    repository = FakeUserRepository()
    service = AuthService(repository)
    await service.register_user(email="alice@example.com", password="supersecret")

    user = await service.authenticate(email="alice@example.com", password="supersecret")

    assert user.email == "alice@example.com"


async def test_authenticate_wrong_password_raises() -> None:
    repository = FakeUserRepository()
    service = AuthService(repository)
    await service.register_user(email="alice@example.com", password="supersecret")

    with pytest.raises(InvalidCredentialsError):
        await service.authenticate(email="alice@example.com", password="wrong-password")


async def test_authenticate_unknown_email_raises() -> None:
    service = AuthService(FakeUserRepository())

    with pytest.raises(InvalidCredentialsError):
        await service.authenticate(email="ghost@example.com", password="whatever")
