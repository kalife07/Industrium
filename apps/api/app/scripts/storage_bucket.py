"""Creates the private bucket for files, or puts its limits right. Safe to run again."""

import asyncio

from app.core.storage import BUCKET, get_storage


async def main() -> None:
    storage = get_storage()
    try:
        await storage.ensure_bucket()
    finally:
        await storage.close()
    print(f"File storage is ready: private bucket '{BUCKET}'")


if __name__ == "__main__":
    asyncio.run(main())
