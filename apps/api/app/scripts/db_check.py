"""Migrations go up, down and up again, and the models match them."""

import asyncio
import subprocess

from app.scripts.throwaway import run, throwaway_database


async def main() -> None:
    async with throwaway_database("industrium_check") as url:
        for step in (["upgrade", "head"], ["downgrade", "base"], ["upgrade", "head"], ["check"]):
            print("alembic", *step, flush=True)
            run("alembic", *step, owner_url=url)


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except subprocess.CalledProcessError as error:  # its own output already explains it
        raise SystemExit(1) from error
