"""Small test files, made on the spot. The location is in the sea off Beirut."""

import io
from typing import Any

from PIL import Image
from PIL.PngImagePlugin import PngInfo

PDF = b"%PDF-1.7\n1 0 obj\n<<>>\nendobj\nstartxref\n9\n%%EOF\n"
SECRET = "SECRET-NOTE"  # noqa: S105


def picture(
    format: str = "JPEG",
    size: tuple[int, int] = (60, 40),
    *,
    orientation: int | None = None,
    mode: str = "RGB",
    **options: Any,
) -> bytes:
    """Left half red, right half blue, with a location and a note hidden in it."""
    image = Image.new(mode, size, "red")
    image.paste(Image.new(mode, (size[0] // 2, size[1]), "blue"), (size[0] // 2, 0))
    exif = Image.Exif()
    exif[0x010F] = SECRET  # the maker of the camera
    if orientation:
        exif[0x0112] = orientation
    exif.get_ifd(0x8825).update({1: "N", 2: (33.0, 54.0, 0.0), 3: "E", 4: (35.0, 28.0, 0.0)})
    if format == "JPEG":
        options = {"quality": 95, "comment": SECRET, "xmp": f"<x>{SECRET}</x>".encode()} | options
    elif format == "PNG":
        notes = PngInfo()
        notes.add_text("Comment", SECRET)
        options = {"pnginfo": notes} | options
    elif format == "WEBP":
        options = {"quality": 95, "xmp": SECRET.encode()} | options
    output = io.BytesIO()
    image.save(output, format, exif=exif, **options)
    return output.getvalue()


def opened(content: bytes) -> Image.Image:
    image = Image.open(io.BytesIO(content))
    image.load()
    return image
