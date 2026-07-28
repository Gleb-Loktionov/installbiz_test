import pytest

from services.retry import parse_retry_after


def test_parses_retry_after_seconds() -> None:
    assert parse_retry_after("12") == 12


@pytest.mark.parametrize("value", [None, "", "not-a-number"])
def test_invalid_retry_after_is_none(value: str | None) -> None:
    assert parse_retry_after(value) is None
