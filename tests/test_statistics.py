from uuid import uuid4

from services.statistics import FileContent, batches, calculate_statistics


def test_calculates_total_and_per_file_counts() -> None:
    first = FileContent(id=uuid4(), name="first.txt", content="0" * 500)
    second = FileContent(id=uuid4(), name="second.txt", content="12" * 250)

    result = calculate_statistics([first, second])

    assert result["total"] == {
        "0": 500,
        "1": 250,
        "2": 250,
        "3": 0,
        "4": 0,
        "5": 0,
        "6": 0,
        "7": 0,
        "8": 0,
        "9": 0,
    }
    assert result["files"][0]["counts"]["0"] == 500
    assert result["files"][1]["counts"]["1"] == 250


def test_batches_values_by_three() -> None:
    values = [f"{index}.txt" for index in range(8)]

    assert list(batches(values)) == [
        ["0.txt", "1.txt", "2.txt"],
        ["3.txt", "4.txt", "5.txt"],
        ["6.txt", "7.txt"],
    ]
