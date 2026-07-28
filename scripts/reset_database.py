import argparse
import asyncio

from sqlalchemy import text

from db.session import engine


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Delete all downloaded files and download jobs.",
    )
    parser.add_argument(
        "--yes",
        action="store_true",
        help="Confirm deletion of all application data.",
    )
    return parser.parse_args()


async def reset_database() -> None:
    try:
        async with engine.begin() as connection:
            await connection.execute(
                text("TRUNCATE TABLE downloaded_files, download_jobs"),
            )
    finally:
        await engine.dispose()


def main() -> None:
    args = parse_args()
    if not args.yes:
        raise SystemExit(
            "Данные не удалены. Для подтверждения добавьте аргумент --yes.",
        )

    asyncio.run(reset_database())
    print("Таблицы downloaded_files и download_jobs очищены.")


if __name__ == "__main__":
    main()
