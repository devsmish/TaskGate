from httpx import ASGITransport, AsyncClient

from app.core.deps import get_user_repository
from app.core.security import create_access_token
from app.main import app
from app.services.auth_service import AuthService
from app.tests.fakes import FakeUserRepository


async def _setup(**profile):
    repository = FakeUserRepository()
    user = await AuthService(repository).register_user(
        email="alice@example.com", password="supersecret", **profile
    )
    app.dependency_overrides[get_user_repository] = lambda: repository
    return user


async def _patch(body: dict, *, user=None):
    headers = {}
    if user is not None:
        headers["Authorization"] = f"Bearer {create_access_token(subject=str(user.id))}"
    try:
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            return await client.patch("/api/v1/users/me", json=body, headers=headers)
    finally:
        app.dependency_overrides.clear()


async def test_update_me_changes_only_the_given_fields() -> None:
    user = await _setup(first_name="Alice", last_name="Smith")

    response = await _patch({"phone_number": "+1234567890"}, user=user)

    assert response.status_code == 200
    body = response.json()
    assert body["phone_number"] == "+1234567890"
    assert body["first_name"] == "Alice"
    assert body["last_name"] == "Smith"


async def test_update_me_updates_several_fields() -> None:
    user = await _setup(first_name="Alice", last_name="Smith")

    response = await _patch({"first_name": "Alicia", "date_of_birth": "1990-05-17"}, user=user)

    assert response.status_code == 200
    body = response.json()
    assert body["first_name"] == "Alicia"
    assert body["date_of_birth"] == "1990-05-17"
    assert body["full_name"] == "Alicia Smith"


async def test_update_me_null_clears_a_field() -> None:
    user = await _setup(phone_number="+111")

    response = await _patch({"phone_number": None}, user=user)

    assert response.status_code == 200
    assert response.json()["phone_number"] is None


async def test_update_me_empty_body_changes_nothing() -> None:
    user = await _setup(first_name="Alice")

    response = await _patch({}, user=user)

    assert response.status_code == 200
    assert response.json()["first_name"] == "Alice"


async def test_update_me_without_token_returns_401() -> None:
    await _setup()

    response = await _patch({"phone_number": "+1234567890"})

    assert response.status_code == 401


async def test_update_me_rejects_invalid_data_and_changes_nothing() -> None:
    user = await _setup(first_name="Alice")

    response = await _patch({"first_name": ""}, user=user)

    assert response.status_code == 422
    assert user.first_name == "Alice"


async def test_update_me_ignores_fields_that_cannot_be_updated() -> None:
    user = await _setup()

    response = await _patch(
        {
            "email": "evil@example.com",
            "is_employee": True,
            "is_active": False,
            "phone_number": "+1234567890",
        },
        user=user,
    )

    assert response.status_code == 200
    assert response.json()["email"] == "alice@example.com"
    assert user.is_employee is False
    assert user.is_active is True
    assert user.phone_number == "+1234567890"


def test_users_me_error_responses_are_documented_in_openapi() -> None:
    paths = app.openapi()["paths"]["/api/v1/users/me"]

    assert "401" in paths["get"]["responses"]
    assert "401" in paths["patch"]["responses"]
