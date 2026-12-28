"""Copies the sign-in settings and email texts from supabase/ to the online project, and connects
the email sender. Everything it asks for is used once and not saved."""

import json
import re
from getpass import getpass
from pathlib import Path
from typing import Any

import httpx2

from app.scripts.throwaway import API_FOLDER

API = "https://api.supabase.com/v1/projects"
REPOSITORY = API_FOLDER.parents[1]


def local_config(repository: Path = REPOSITORY) -> dict[str, Any]:
    """supabase/config.jsonc is JSON with comment lines and commas before closing brackets."""
    text = (repository / "supabase/config.jsonc").read_text(encoding="utf-8")
    text = re.sub(r"^\s*//.*$", "", text, flags=re.MULTILINE)
    config: dict[str, Any] = json.loads(re.sub(r",(\s*[}\]])", r"\1", text))
    return config


def from_repository(site_url: str) -> dict[str, Any]:
    """Whether people can sign up isn't here, so running this again never reopens it."""
    auth = local_config()["auth"]
    email = auth["email"]
    settings = {
        "site_url": site_url,
        "uri_allow_list": ",".join(auth["additional_redirect_urls"]),
        "password_min_length": auth["minimum_password_length"],
        "external_anonymous_users_enabled": auth["enable_anonymous_sign_ins"],
        "external_email_enabled": email["enabled"],
        "mailer_autoconfirm": not email["enable_confirmations"],
        "mailer_secure_email_change_enabled": email["double_confirm_changes"],
        "mailer_otp_exp": email["otp_expiry"],
        # Counts attempts per visitor instead of per server. The web app sends the address.
        "security_sb_forwarded_for_enabled": True,
    }
    for name, template in email["template"].items():
        settings[f"mailer_subjects_{name}"] = template["subject"]
        settings[f"mailer_templates_{name}_content"] = (
            REPOSITORY / template["content_path"]
        ).read_text(encoding="utf-8")
    return settings


def sender() -> dict[str, Any]:
    print("From your email service's SMTP page:")
    return {
        "smtp_host": input("  Server: ").strip(),
        "smtp_port": input("  Port [587]: ").strip() or "587",
        "smtp_user": input("  Login: ").strip(),
        "smtp_pass": getpass("  Password or key (not shown): ").strip(),
        "smtp_admin_email": input("  Address the emails come from: ").strip(),
        "smtp_sender_name": "Industrium",
        "smtp_max_frequency": 60,  # seconds between two emails to the same person
        "rate_limit_email_sent": 30,  # an hour, for the whole project
    }


def send(project: str, token: str, settings: dict[str, Any], http: httpx2.Client) -> None:
    answer = http.patch(
        f"{API}/{project}/config/auth",
        headers={"Authorization": f"Bearer {token}"},
        json=settings,
    )
    if not answer.is_success:
        try:
            reason = answer.json()["message"]
        except ValueError, KeyError, TypeError:
            reason = "no explanation"
        raise SystemExit(f"Supabase refused the settings (HTTP {answer.status_code}): {reason}")
    saved = answer.json()
    # Supabase answers with a mask instead of the password.
    different = [name for name in settings if name != "smtp_pass" and saved[name] != settings[name]]
    if different:
        raise SystemExit(f"Supabase kept another value for: {', '.join(different)}")


def main(project: str) -> None:
    site_url = input("Address of the web app, such as https://….vercel.app: ").strip().rstrip("/")
    if not re.fullmatch(r"https://[^/\s,]+", site_url):
        raise SystemExit("It must start with https:// and have nothing after the name.")
    settings = from_repository(site_url) | sender()
    token = getpass("Supabase access token (not shown): ").strip()
    with httpx2.Client(timeout=30) as http:
        send(project, token, settings, http)
    print(f"Saved {len(settings)} settings. You can now delete the access token in Supabase.")
