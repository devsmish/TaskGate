import pytest
from pydantic import ValidationError

from app.schemas.user import UserUpdate


def test_empty_payload_is_valid_and_changes_nothing() -> None:
    assert UserUpdate().model_dump(exclude_unset=True) == {}


def test_only_provided_fields_are_dumped() -> None:
    update = UserUpdate(phone_number="+1234567890")

    assert update.model_dump(exclude_unset=True) == {"phone_number": "+1234567890"}


def test_explicit_null_is_kept_so_a_field_can_be_cleared() -> None:
    update = UserUpdate(phone_number=None)

    assert update.model_dump(exclude_unset=True) == {"phone_number": None}


def test_rejects_empty_first_name() -> None:
    with pytest.raises(ValidationError):
        UserUpdate(first_name="")


def test_rejects_too_long_phone_number() -> None:
    with pytest.raises(ValidationError):
        UserUpdate(phone_number="1" * 33)


def test_rejects_invalid_date_of_birth() -> None:
    with pytest.raises(ValidationError):
        UserUpdate(date_of_birth="not-a-date")


def test_ignores_fields_that_cannot_be_updated() -> None:
    update = UserUpdate(email="x@example.com", is_employee=True, phone_number="1")

    assert update.model_dump(exclude_unset=True) == {"phone_number": "1"}
