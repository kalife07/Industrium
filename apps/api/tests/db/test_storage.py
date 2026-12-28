"""The real local Supabase Storage, in a bucket that exists only during the test."""

import asyncio
import logging
from datetime import timedelta
from uuid import uuid4

import httpx2
import pytest

from app.core.config import get_settings
from app.core.errors import ApiError
from app.core.storage import MAX_BYTES, Storage

LINK = timedelta(minutes=5)


async def send(url: str, content: bytes, mime_type: str = "image/png") -> int:
    """The browser's part: no key, only the link."""
    async with httpx2.AsyncClient(timeout=30) as browser:
        answer = await browser.put(url, content=content, headers={"Content-Type": mime_type})
        return answer.status_code


async def fetch(url: str) -> httpx2.Response:
    async with httpx2.AsyncClient() as browser:
        return await browser.get(url)


async def journey(storage: Storage, bucket: str) -> None:
    await storage.ensure_bucket()
    await storage.ensure_bucket()

    link, _ = await storage.upload_link("quarantine/one")
    assert await storage.read("quarantine/one") is None
    assert await send(link, b"<html>", "text/html") == 400
    assert await send(link, b"0" * (MAX_BYTES + 1)) in {400, 413}
    assert await send(link, b"content") == 200
    assert await send(link, b"replaced") == 400  # a link can't change a file
    assert await storage.read("quarantine/one") == b"content"

    for version in (b"first", b"second"):  # finishing an upload may be tried again
        await storage.save("final/one.png", version, "image/png")
    links = await storage.links(["final/one.png", "final/missing.png"], LINK)
    assert list(links) == ["final/one.png"]
    opened = await fetch(links["final/one.png"])
    assert (opened.content, opened.headers["content-type"]) == (b"second", "image/png")
    assert await storage.links([], LINK) == {}

    base = links["final/one.png"].split("/object/")[0]
    for address in (f"/object/{bucket}/final/one.png", f"/object/public/{bucket}/final/one.png"):
        assert not (await fetch(base + address)).is_success  # no link, no file

    await storage.remove(["final/one.png", "quarantine/one", "never-there"])
    assert await storage.read("final/one.png") is None


def test_the_life_of_a_file(caplog: pytest.LogCaptureFixture) -> None:
    async def go() -> None:
        settings = get_settings()
        bucket = f"industrium-test-{uuid4()}"
        key = settings.supabase_secret_key.get_secret_value()
        storage = Storage(str(settings.supabase_url), key, bucket)
        try:
            await journey(storage, bucket)
        finally:
            await storage._send("POST", f"/bucket/{bucket}/empty")
            await storage._send("DELETE", f"/bucket/{bucket}")
            await storage.close()

    caplog.set_level(logging.INFO)
    asyncio.run(go())
    assert "token=" not in "".join(
        record.getMessage() for record in caplog.records if record.name.startswith("app")
    )


def test_when_storage_is_down(caplog: pytest.LogCaptureFixture) -> None:
    async def go() -> None:
        storage = Storage("http://127.0.0.1:1", "key")
        try:
            with pytest.raises(ApiError) as error:
                await storage.read("private-path")
            assert (error.value.status, error.value.body.code) == (503, "STORAGE_UNAVAILABLE")
            await storage.remove(["private-path"])  # only logged
        finally:
            await storage.close()

    asyncio.run(go())
    assert "1 stored files could not be deleted" in caplog.text
    assert "private-path" not in caplog.text
