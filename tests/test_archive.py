from io import BytesIO
from zipfile import ZIP_DEFLATED, ZipFile

import pytest

from services.archive import ArchiveValidationError, parse_download_archive


def make_zip(files: dict[str, bytes]) -> bytes:
    buffer = BytesIO()
    with ZipFile(buffer, "w", ZIP_DEFLATED) as archive:
        for name, content in files.items():
            archive.writestr(name, content)
    return buffer.getvalue()


def test_parses_expected_digit_files() -> None:
    archive = make_zip({"one.txt": b"1" * 500, "two.txt": b"20" * 250})

    files = parse_download_archive(
        archive,
        ["one.txt", "two.txt"],
        max_uncompressed_bytes=2000,
    )

    assert [file.name for file in files] == ["one.txt", "two.txt"]
    assert files[0].content == "1" * 500
    assert len(files[0].sha256) == 64


@pytest.mark.parametrize(
    ("files", "expected_names"),
    [
        ({"../secret.txt": b"1" * 500}, ["../secret.txt"]),
        ({"nested/file.txt": b"1" * 500}, ["nested/file.txt"]),
        ({"wrong.txt": b"1" * 500}, ["expected.txt"]),
        ({"invalid.txt": b"x" * 500}, ["invalid.txt"]),
        ({"short.txt": b"1" * 499}, ["short.txt"]),
    ],
)
def test_rejects_invalid_archives(
    files: dict[str, bytes],
    expected_names: list[str],
) -> None:
    with pytest.raises(ArchiveValidationError):
        parse_download_archive(
            make_zip(files),
            expected_names,
            max_uncompressed_bytes=2000,
        )


def test_rejects_non_zip_response() -> None:
    with pytest.raises(ArchiveValidationError):
        parse_download_archive(
            b"not a zip",
            ["one.txt"],
            max_uncompressed_bytes=2000,
        )
