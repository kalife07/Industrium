"""Private files in Supabase Storage. Never log a path or a link: whoever has a link can open it."""

import logging
from collections.abc import Sequence
from datetime import UTC, datetime, timedelta
from functools import lru_cache
from http import HTTPStatus
from itertools import batched
from typing import Annotated, Any
from urllib.parse import quote

import httpx2
from fastapi import Depends

from app.core.config import get_settings
from app.core.errors import ApiError

BUCKET = "documents"
MAX_BYTES = 20 * 1024 * 1024
MIME_TYPES = ("application/pdf", "image/jpeg", "image/png", "image/webp")
UPLOAD_LINK = timedelta(hours=2)  # Supabase decides this

logger = logging.getLogger(__name__)
logging.getLogger("httpx2").setLevel(logging.WARNING)  # it logs every address, links included


class Storage:
    def __init__(self, url: str, key: str, bucket: str = BUCKET) -> None:
        self._url = f"{url.rstrip('/')}/storage/v1"
        self.bucket = bucket
        self._http = httpx2.AsyncClient(headers={"apikey": key}, timeout=30)

    async def close(self) -> None:
        await self._http.aclose()

    async def upload_link(self, path: str) -> tuple[str, datetime]:
        """Lets the browser send one file, once, without seeing our key."""
        expires_at = datetime.now(UTC) + UPLOAD_LINK
        answer = await self._send("POST", f"/object/upload/sign/{self.bucket}/{quote(path)}")
        return self._url + answer.json()["url"], expires_at

    async def read(self, path: str) -> bytes | None:
        """The file, or None if it isn't there."""
        answer = await self._send(
            "GET", f"/object/{self.bucket}/{quote(path)}", may_be_missing=True
        )
        return answer.content if answer.is_success else None

    async def save(self, path: str, content: bytes, mime_type: str) -> None:
        await self._send(
            "POST",
            f"/object/{self.bucket}/{quote(path)}",
            content=content,
            headers={"Content-Type": mime_type, "x-upsert": "true"},
        )

    async def links(self, paths: Sequence[str], lasting: timedelta) -> dict[str, str]:
        """Links to open the files. A file that isn't there gets none."""
        if not paths:
            return {}
        answer = await self._send(
            "POST",
            f"/object/sign/{self.bucket}",
            json={"expiresIn": int(lasting.total_seconds()), "paths": list(paths)},
        )
        return {
            item["path"]: self._url + item["signedURL"]
            for item in answer.json()
            if item.get("signedURL")
        }

    async def remove(self, paths: Sequence[str]) -> None:
        """Runs after the answer was sent, so a failure is only logged. The file is unreachable."""
        try:
            for some in batched(paths, 1000, strict=False):  # the most Supabase takes at once
                await self._send("DELETE", f"/object/{self.bucket}", json={"prefixes": some})
        except ApiError:
            logger.error("%d stored files could not be deleted", len(paths))

    async def bucket_rules(self) -> dict[str, Any] | None:
        answer = await self._send("GET", f"/bucket/{self.bucket}", may_be_missing=True)
        return answer.json() if answer.is_success else None

    async def ensure_bucket(self) -> None:
        """Private, with the same limits as the API, so storage refuses the rest by itself."""
        rules = {
            "public": False,
            "file_size_limit": MAX_BYTES,
            "allowed_mime_types": list(MIME_TYPES),
        }
        if await self.bucket_rules():
            await self._send("PUT", f"/bucket/{self.bucket}", json=rules)
        else:
            names = {"id": self.bucket, "name": self.bucket}
            await self._send("POST", "/bucket", json=names | rules)

    async def _send(
        self, method: str, address: str, *, may_be_missing: bool = False, **options: Any
    ) -> httpx2.Response:
        try:
            answer = await self._http.request(method, self._url + address, **options)
        except httpx2.HTTPError as error:
            problem = type(error).__name__
        else:
            if answer.is_success or (may_be_missing and _is_missing(answer)):
                return answer
            problem = f"HTTP {answer.status_code}"
        logger.error("Storage: %s failed with %s", method, problem)
        # Without the original error, which contains the address.
        raise ApiError(
            HTTPStatus.SERVICE_UNAVAILABLE, "STORAGE_UNAVAILABLE", "Files can't be reached."
        ) from None


def _is_missing(answer: httpx2.Response) -> bool:
    """Storage answers 400 for a missing file, with the real status in the text."""
    if answer.status_code == HTTPStatus.NOT_FOUND:
        return True
    return answer.status_code == HTTPStatus.BAD_REQUEST and '"404"' in answer.text


@lru_cache
def get_storage() -> Storage:
    settings = get_settings()
    return Storage(str(settings.supabase_url), settings.supabase_secret_key.get_secret_value())


FileStorage = Annotated[Storage, Depends(get_storage)]
