"""Keeps files in memory. tests/db/test_storage.py checks the real one."""

from collections.abc import Sequence
from datetime import UTC, datetime, timedelta

from app.core.storage import Storage


class FakeStorage(Storage):
    def __init__(self) -> None:
        self.files: dict[str, tuple[bytes, str]] = {}
        self.lasting: list[timedelta] = []

    async def upload_link(self, path: str) -> tuple[str, datetime]:
        return f"http://storage.test/upload/{path}", datetime(2026, 6, 15, 12, tzinfo=UTC)

    async def read(self, path: str) -> bytes | None:
        return self.files[path][0] if path in self.files else None

    async def save(self, path: str, content: bytes, mime_type: str) -> None:
        self.files[path] = (content, mime_type)

    async def links(self, paths: Sequence[str], lasting: timedelta) -> dict[str, str]:
        self.lasting.append(lasting)
        return {path: f"http://storage.test/{path}" for path in paths if path in self.files}

    async def remove(self, paths: Sequence[str]) -> None:
        for path in paths:
            self.files.pop(path, None)

    def receive(self, upload_url: str, content: bytes) -> None:
        """What the browser does with the link."""
        path = upload_url.removeprefix("http://storage.test/upload/")
        self.files[path] = (content, "application/octet-stream")
