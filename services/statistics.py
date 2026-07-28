from collections import Counter
from collections.abc import Iterable
from dataclasses import dataclass
from uuid import UUID

DIGITS = tuple(str(value) for value in range(10))


@dataclass(frozen=True, slots=True)
class FileContent:
    id: UUID
    name: str
    content: str


def calculate_statistics(files: Iterable[FileContent]) -> dict[str, object]:
    total = Counter({digit: 0 for digit in DIGITS})
    per_file: list[dict[str, object]] = []

    for file in files:
        counts = Counter(file.content)
        total.update(counts)
        per_file.append(
            {
                "id": file.id,
                "name": file.name,
                "counts": {digit: counts[digit] for digit in DIGITS},
            },
        )

    return {
        "total": {digit: total[digit] for digit in DIGITS},
        "files": per_file,
    }


def batches(values: list[str]) -> Iterable[list[str]]:
    for start in range(0, len(values), 3):
        yield values[start : start + 3]
