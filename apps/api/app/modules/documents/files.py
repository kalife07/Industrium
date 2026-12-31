"""Decides what an uploaded file really is, and removes what it shouldn't carry."""

import io
import logging
import warnings
from collections.abc import Iterable
from dataclasses import dataclass
from typing import Any

from PIL import Image, ImageOps, UnidentifiedImageError
from PIL.JpegImagePlugin import get_sampling

from app.core.storage import MAX_BYTES

MAX_PIXELS = 64_000_000  # above a 48-megapixel phone photo. Protects the server's memory.
PHOTO_SIDE = 2048
MAP_SIDE = 4096  # small street names must stay readable
PHOTO_QUALITY = 85
ORIENTATION = 0x0112
MIME_TYPE = {"JPEG": "image/jpeg", "PNG": "image/png", "WEBP": "image/webp"}
MAP_FORMATS = ("JPEG", "PNG")


logger = logging.getLogger(__name__)


class FileRejectedError(Exception):
    def __init__(self, reason: str) -> None:
        super().__init__(reason)
        self.reason = reason


@dataclass(frozen=True)
class CheckedFile:
    content: bytes
    mime_type: str


def check(content: bytes, *, is_photo: bool, is_map: bool = False) -> CheckedFile:
    """Goes by the content. The file's name and announced type are not trusted."""
    if len(content) > MAX_BYTES:
        raise FileRejectedError("TOO_LARGE")
    if content.startswith(b"%PDF-"):
        if is_photo or is_map:
            raise FileRejectedError("WRONG_TYPE")
        if b"startxref" not in content[-4096:]:  # the end of the file is missing
            raise FileRejectedError("DAMAGED")
        return CheckedFile(content, "application/pdf")

    try:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")  # e.g. odd metadata, which is dropped anyway
            if is_map:
                clean = _photo(content, MAP_SIDE, MAP_FORMATS)
            else:
                clean = _photo(content) if is_photo else _scan(content)
    except FileRejectedError:
        raise
    except UnidentifiedImageError as error:
        raise FileRejectedError("WRONG_TYPE") from error
    except Image.DecompressionBombError as error:
        raise FileRejectedError("TOO_MANY_PIXELS") from error
    except Exception as error:  # a broken file can make Pillow raise almost anything
        logger.warning("An uploaded image could not be read: %s", type(error).__name__)
        raise FileRejectedError("DAMAGED") from error
    if len(clean.content) > MAX_BYTES:
        raise FileRejectedError("TOO_LARGE")
    return clean


def _open(content: bytes, formats: Iterable[str] = MIME_TYPE) -> Image.Image:
    image = Image.open(io.BytesIO(content), formats=list(formats))
    if image.width * image.height > MAX_PIXELS:  # known before anything is decoded
        raise FileRejectedError("TOO_MANY_PIXELS")
    return image


def _photo(
    content: bytes, side: int = PHOTO_SIDE, formats: Iterable[str] = MIME_TYPE
) -> CheckedFile:
    """Small enough for a phone connection. A new JPEG, so nothing hidden is kept."""
    image = _open(content, formats)
    color_profile = image.info.get("icc_profile")
    image.draft("RGB", (side, side))  # reads a large JPEG at a lower size
    image.thumbnail((side, side))
    image = ImageOps.exif_transpose(image)
    if image.has_transparency_data:
        image = image.convert("RGBA")
        white = Image.new("RGBA", image.size, "white")
        image = Image.alpha_composite(white, image)
    if image.mode != "RGB":
        image, color_profile = image.convert("RGB"), None
    return _saved(image, "JPEG", color_profile, quality=PHOTO_QUALITY, optimize=True)


def _scan(content: bytes) -> CheckedFile:
    """A photographed paper must stay readable, so it keeps its size and quality."""
    image = _open(content)
    format = "JPEG" if image.format == "MPO" else str(image.format)  # MPO: several JPEGs in one
    color_profile = image.info.get("icc_profile")
    orientation = image.getexif().get(ORIENTATION)
    options: dict[str, Any] = {}
    if format == "JPEG":  # the settings it was saved with
        options = {"qtables": image.quantization, "subsampling": get_sampling(image)}  # type: ignore[attr-defined]
    elif format == "WEBP":
        options = {"quality": 95}
    if orientation:
        exif = Image.Exif()
        exif[ORIENTATION] = orientation
        options["exif"] = exif
    return _saved(image, format, color_profile, **options)


def _saved(
    image: Image.Image, format: str, color_profile: bytes | None, **options: Any
) -> CheckedFile:
    image.load()
    image.info = {}  # comments, location and other notes that Pillow might write again
    output = io.BytesIO()
    image.save(output, format, icc_profile=color_profile, **options)
    return CheckedFile(output.getvalue(), MIME_TYPE[format])
