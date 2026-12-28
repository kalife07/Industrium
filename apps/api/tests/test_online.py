"""Nothing here reaches the internet."""

from pathlib import Path
from typing import Any

import httpx2
import pytest

from app.scripts.api_role import scram
from app.scripts.online import load
from app.scripts.sign_in_settings import from_repository, send

PASSWORD = "p" * 24
GOOD = {
    "SUPABASE_URL": "https://abc.supabase.co",
    "SUPABASE_PUBLISHABLE_KEY": "sb_publishable_x",
    "SUPABASE_SECRET_KEY": "sb_secret_x",
    "DATABASE_URL": f"postgresql+asyncpg://app_api.abc:{PASSWORD}"
    "@aws-1-eu-central-1.pooler.supabase.com:5432/postgres?ssl=require",
    "MIGRATION_DATABASE_URL": f"postgresql+asyncpg://postgres.abc:{PASSWORD}owner"
    "@aws-1-eu-central-1.pooler.supabase.com:5432/postgres?ssl=require",
}


def write(folder: Path, **changes: str | None) -> Path:
    file = folder / ".env.online"
    values = {name: value for name, value in (GOOD | changes).items() if value is not None}
    file.write_text("\n".join(f"{name}={value}" for name, value in values.items()))
    return file


def test_complete_settings(tmp_path: Path) -> None:
    assert load(write(tmp_path)).project == "abc"


def test_a_value_from_the_terminal_does_not_win(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("SUPABASE_URL", "https://other.supabase.co")
    assert load(write(tmp_path)).project == "abc"


@pytest.mark.parametrize(
    ("name", "value", "reason"),
    [
        ("SUPABASE_SECRET_KEY", None, "SUPABASE_SECRET_KEY"),
        ("SUPABASE_SECRET_KEY", "eyJ-old-key", "sb_secret_"),
        ("SUPABASE_URL", "http://127.0.0.1:54321", "https://<project>"),
        ("SUPABASE_URL", "https://other.supabase.co", "of the project in SUPABASE_URL"),
        ("DATABASE_URL", GOOD["DATABASE_URL"].replace(":5432", ":6543"), "port 5432"),
        ("DATABASE_URL", GOOD["DATABASE_URL"].replace("?ssl=require", ""), "ssl=require"),
        ("DATABASE_URL", GOOD["DATABASE_URL"].replace("app_api", "postgres"), "app_api"),
        ("DATABASE_URL", f"{PASSWORD}-in-the-wrong-place", "DATABASE_URL"),
        ("MIGRATION_DATABASE_URL", GOOD["DATABASE_URL"], "different passwords"),
    ],
)
def test_wrong_settings_are_explained_without_showing_them(
    tmp_path: Path, name: str, value: str | None, reason: str
) -> None:
    with pytest.raises(SystemExit, match=reason) as stopped:
        load(write(tmp_path, **{name: value}))
    assert PASSWORD not in str(stopped.value)


def test_sign_in_settings_come_from_the_repository() -> None:
    settings = from_repository("https://test.example")
    assert settings["site_url"] == "https://test.example"
    assert settings["mailer_autoconfirm"] is False
    assert settings["password_min_length"] == 8
    for name in ("confirmation", "recovery"):
        assert "Industrium" in settings[f"mailer_subjects_{name}"]
        assert "{{ .SiteURL }}" in settings[f"mailer_templates_{name}_content"]


def answering(status: int, body: Any) -> httpx2.Client:
    return httpx2.Client(
        transport=httpx2.MockTransport(lambda _: httpx2.Response(status, json=body))
    )


def test_settings_that_supabase_does_not_keep_are_reported() -> None:
    settings = {"site_url": "https://test.example", "smtp_pass": "secret"}
    send("abc", "token", settings, answering(200, settings | {"smtp_pass": "masked"}))
    with pytest.raises(SystemExit, match="another value for: site_url"):
        send("abc", "token", settings, answering(200, {"site_url": "http://localhost:3000"}))
    with pytest.raises(SystemExit, match=r"HTTP 401.*Unauthorized"):
        send("abc", "token", settings, answering(401, {"message": "Unauthorized"}))


def test_a_role_password_is_never_sent_as_it_is() -> None:
    sent = scram(PASSWORD)
    assert sent.startswith("SCRAM-SHA-256$4096:")
    assert PASSWORD not in sent
    with pytest.raises(SystemExit):
        scram("pässword")
