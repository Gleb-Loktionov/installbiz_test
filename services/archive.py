from dataclasses import dataclass
from hashlib import sha256
from io import BytesIO
from pathlib import PurePosixPath
from zipfile import BadZipFile, ZipFile


class ArchiveValidationError(ValueError):
    """Raised when a downloaded archive cannot be trusted."""


@dataclass(frozen=True, slots=True)
class ValidatedFile:
    name: str
    content: str
    sha256: str


def parse_download_archive(
    archive_bytes: bytes,
    expected_names: list[str],
    *,
    max_uncompressed_bytes: int,
) -> list[ValidatedFile]:
    expected = set(expected_names)
    if len(expected) != len(expected_names):
        raise ArchiveValidationError("В запросе есть повторяющиеся имена файлов")

    try:
        with ZipFile(BytesIO(archive_bytes)) as archive:
            entries = archive.infolist()
            if any(entry.is_dir() for entry in entries):
                raise ArchiveValidationError("ZIP не должен содержать каталоги")
            entry_names = [entry.filename for entry in entries]

            if len(entry_names) != len(set(entry_names)):
                raise ArchiveValidationError("ZIP содержит повторяющиеся имена")

            for name in entry_names:
                path = PurePosixPath(name.replace("\\", "/"))
                if (
                    path.is_absolute()
                    or len(path.parts) != 1
                    or path.name != name
                    or name in {"", ".", ".."}
                ):
                    raise ArchiveValidationError(
                        f"Небезопасное имя файла в ZIP: {name!r}",
                    )

            if set(entry_names) != expected:
                missing = sorted(expected - set(entry_names))
                unexpected = sorted(set(entry_names) - expected)
                raise ArchiveValidationError(
                    "Состав ZIP не совпадает с запросом: "
                    f"отсутствуют={missing}, лишние={unexpected}",
                )

            total_size = sum(entry.file_size for entry in entries)
            if total_size > max_uncompressed_bytes:
                raise ArchiveValidationError(
                    "Распакованный ZIP превышает допустимый размер",
                )

            result: list[ValidatedFile] = []
            for entry in entries:
                raw_content = archive.read(entry)
                try:
                    content = raw_content.decode("ascii")
                except UnicodeDecodeError as error:
                    raise ArchiveValidationError(
                        f"Файл {entry.filename!r} содержит не-ASCII данные",
                    ) from error

                if len(content) != 500 or any(
                    character < "0" or character > "9" for character in content
                ):
                    raise ArchiveValidationError(
                        f"Файл {entry.filename!r} должен содержать ровно 500 цифр",
                    )

                result.append(
                    ValidatedFile(
                        name=entry.filename,
                        content=content,
                        sha256=sha256(raw_content).hexdigest(),
                    ),
                )
    except BadZipFile as error:
        raise ArchiveValidationError("Удалённый API вернул повреждённый ZIP") from error

    return result
