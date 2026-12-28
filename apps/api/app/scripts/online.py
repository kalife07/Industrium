"""Prepares the online version from your computer. See docs/launch.md.

    pnpm online migrate    tables, the API's own database password, private file storage
    pnpm online sign-in    sign-in settings, email texts and the email sender
    pnpm online demo       fictional data for your own, still empty, account
    pnpm online check      tries everything above for real

It reads only .env.online, so nothing comes from the local settings by mistake, and it never prints
a password or a key.
"""

import asyncio
import os
import subprocess
from argparse import ArgumentParser
from pathlib import Path

from pydantic import PostgresDsn, SecretStr, ValidationError
from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy import URL, make_url

from app import seed
from app.scripts import online_check, sign_in_settings
from app.scripts.throwaway import API_FOLDER, run

FILE = API_FOLDER / ".env.online"


class OnlineSettings(BaseSettings):
    model_config = SettingsConfigDict(extra="ignore", hide_input_in_errors=True)

    supabase_url: str
    supabase_publishable_key: SecretStr
    supabase_secret_key: SecretStr
    database_url: PostgresDsn
    migration_database_url: PostgresDsn

    @property
    def project(self) -> str:
        return self.supabase_url.removeprefix("https://").split(".")[0]

    def problems(self) -> list[str]:
        """In words, without any value."""
        found = []
        if self.supabase_url != f"https://{self.project}.supabase.co" or not self.project:
            found.append("SUPABASE_URL must look like https://<project>.supabase.co")
        if not self.supabase_publishable_key.get_secret_value().startswith("sb_publishable_"):
            found.append("SUPABASE_PUBLISHABLE_KEY must start with sb_publishable_")
        if not self.supabase_secret_key.get_secret_value().startswith("sb_secret_"):
            found.append("SUPABASE_SECRET_KEY must start with sb_secret_")
        api, owner = make_url(str(self.database_url)), make_url(str(self.migration_database_url))
        for name, url, role in (
            ("DATABASE_URL", api, "app_api"),
            ("MIGRATION_DATABASE_URL", owner, "postgres"),
        ):
            found += [f"{name} {problem}" for problem in self._wrong(url, role)]
        if api.password == owner.password:
            found.append("The two database addresses must have different passwords")
        return found

    def _wrong(self, url: URL, role: str) -> list[str]:
        wrong = []
        if url.username != f"{role}.{self.project}":
            wrong.append(f"must use the user {role}.<project>, of the project in SUPABASE_URL")
        if not (url.host or "").endswith(".pooler.supabase.com") or url.port != 5432:
            wrong.append("must use the session pooler: ….pooler.supabase.com, port 5432")
        if url.query.get("ssl") != "require":
            wrong.append("must end with ?ssl=require")
        if len(str(url.password or "")) < 20:
            wrong.append("needs a password of at least 20 characters")
        return wrong


def load(file: Path = FILE) -> OnlineSettings:
    if not file.exists():
        raise SystemExit(f"{file.name} doesn't exist yet. See docs/launch.md.")
    # Without this, a value exported in the terminal would win over the file.
    for name in OnlineSettings.model_fields:
        os.environ.pop(name.upper(), None)
    try:
        settings = OnlineSettings(_env_file=file)
    except ValidationError as error:
        names = sorted({str(problem["loc"][0]).upper() for problem in error.errors()})
        raise SystemExit(f"{file.name}: missing or not valid: {', '.join(names)}") from None
    if problems := settings.problems():
        raise SystemExit("\n".join([f"{file.name}:", *(f"- {problem}" for problem in problems)]))
    return settings


def use(settings: OnlineSettings) -> None:
    """The other modules read these, and prefer them to the local .env."""
    os.environ |= {
        "SUPABASE_URL": settings.supabase_url,
        "SUPABASE_SECRET_KEY": settings.supabase_secret_key.get_secret_value(),
        "DATABASE_URL": str(settings.database_url),
        "MIGRATION_DATABASE_URL": str(settings.migration_database_url),
    }


def main() -> None:
    parser = ArgumentParser(prog="pnpm online")
    parser.add_argument("step", choices=["migrate", "sign-in", "demo", "check"])
    step = parser.parse_args().step
    settings = load()
    use(settings)
    owner_url = str(settings.migration_database_url)
    print(f"Supabase project {settings.project}", flush=True)

    if step == "migrate":
        for command in (
            ["alembic", "upgrade", "head"],
            ["app.scripts.api_role"],
            ["app.scripts.storage_bucket"],
        ):
            run(*command, owner_url=owner_url)
    elif step == "sign-in":
        sign_in_settings.main(settings.project)
    elif step == "demo":
        email = input("The email you signed up with online: ").strip().lower()
        asyncio.run(seed.fill_own_account(owner_url, email))
        print("Done. Sign in online to see it.")
    else:
        key = settings.supabase_publishable_key.get_secret_value()
        raise SystemExit(asyncio.run(online_check.main(owner_url, key)))


if __name__ == "__main__":
    try:
        main()
    except subprocess.CalledProcessError as error:  # its own output already explains it
        raise SystemExit(1) from error
