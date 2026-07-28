from uuid import uuid4

import pytest
from pydantic import ValidationError

from api.schemas import CalculationRequest


def test_accepts_explicit_selection() -> None:
    file_id = uuid4()
    request = CalculationRequest(file_ids=[file_id])

    assert request.file_ids == [file_id]
    assert request.select_all is False


def test_accepts_select_all_with_exclusions() -> None:
    excluded = uuid4()
    request = CalculationRequest(
        select_all=True,
        excluded_file_ids=[excluded],
    )

    assert request.excluded_file_ids == [excluded]


def test_rejects_empty_selection() -> None:
    with pytest.raises(ValidationError):
        CalculationRequest()
