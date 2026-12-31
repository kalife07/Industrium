import contextlib
import io
import random
import struct
import zlib

import pytest
from PIL import Image

from app.core.storage import MAX_BYTES
from app.modules.documents import files
from tests.images import PDF, SECRET, opened, picture

GPS = 0x8825


def reason(content: bytes, *, is_photo: bool) -> str:
    with pytest.raises(files.FileRejectedError) as error:
        files.check(content, is_photo=is_photo)
    return error.value.reason


@pytest.mark.parametrize("format", ["JPEG", "PNG", "WEBP"])
@pytest.mark.parametrize("is_photo", [True, False])
def test_location_and_notes_are_removed(format: str, is_photo: bool) -> None:
    original = picture(format, orientation=6)
    assert SECRET.encode() in original
    assert opened(original).getexif().get_ifd(GPS)  # the test file really has a location

    checked = files.check(original, is_photo=is_photo)
    assert SECRET.encode() not in checked.content
    image = opened(checked.content)
    assert not image.getexif().get_ifd(GPS)
    assert set(image.getexif()) <= {files.ORIENTATION}
    assert not set(image.info) & {"comment", "Comment", "xmp"}


def test_a_scan_keeps_its_type_size_and_direction() -> None:
    for format, mime_type in files.MIME_TYPE.items():
        checked = files.check(picture(format, orientation=6), is_photo=False)
        assert checked.mime_type == mime_type
        image = opened(checked.content)
        assert image.size == (60, 40)
        assert image.getexif()[files.ORIENTATION] == 6


def test_a_scan_keeps_its_quality() -> None:
    original = opened(picture("JPEG", quality=80))
    checked = opened(files.check(picture("JPEG", quality=80), is_photo=False).content)
    assert checked.quantization == original.quantization  # type: ignore[attr-defined]


def test_a_photo_becomes_a_small_upright_jpeg() -> None:
    checked = files.check(picture("PNG", (3000, 1500), orientation=6), is_photo=True)
    assert checked.mime_type == "image/jpeg"
    image = opened(checked.content)
    assert image.size == (1024, 2048)  # turned, and at most 2048 on its longer side
    red, _, blue = image.getpixel((500, 100))  # type: ignore[misc]
    assert red > 200 > blue  # what was on the left is now at the top


def test_a_map_is_a_larger_jpeg() -> None:
    for format in files.MAP_FORMATS:
        original = picture(format, (6000, 3000))
        checked = files.check(original, is_photo=False, is_map=True)
        assert checked.mime_type == "image/jpeg"
        assert opened(checked.content).size == (4096, 2048)
        assert SECRET.encode() not in checked.content
    for wrong in (picture("WEBP"), PDF, b"<svg/>"):
        with pytest.raises(files.FileRejectedError, match="WRONG_TYPE"):
            files.check(wrong, is_photo=False, is_map=True)


def test_a_small_photo_is_not_enlarged() -> None:
    assert opened(files.check(picture(), is_photo=True).content).size == (60, 40)


def test_a_transparent_photo_gets_a_white_background() -> None:
    output = io.BytesIO()
    Image.new("RGBA", (10, 10), (0, 0, 0, 0)).save(output, "PNG")
    image = opened(files.check(output.getvalue(), is_photo=True).content)
    assert image.getpixel((5, 5)) == (255, 255, 255)


def test_other_color_types() -> None:
    for mode in ("L", "CMYK"):
        for is_photo in (True, False):
            files.check(picture("JPEG", mode=mode), is_photo=is_photo)


def test_several_pictures_in_one_file() -> None:
    """Many phones add a second picture. Only the main one is kept."""
    output = io.BytesIO()
    first, second = (Image.new("RGB", (20, 10), color) for color in ("red", "blue"))
    first.save(output, "MPO", save_all=True, append_images=[second])
    assert opened(output.getvalue()).format == "MPO"
    for is_photo in (True, False):
        assert opened(files.check(output.getvalue(), is_photo=is_photo).content).format == "JPEG"


def test_pdf() -> None:
    assert files.check(PDF, is_photo=False) == files.CheckedFile(PDF, "application/pdf")
    assert reason(PDF, is_photo=True) == "WRONG_TYPE"
    assert reason(PDF[:20], is_photo=False) == "DAMAGED"


@pytest.mark.parametrize("is_photo", [True, False])
def test_refused_files(is_photo: bool, monkeypatch: pytest.MonkeyPatch) -> None:
    gif = io.BytesIO()
    Image.new("RGB", (5, 5)).save(gif, "GIF")
    tiff = io.BytesIO()
    Image.new("RGB", (5, 5)).save(tiff, "TIFF")
    for content in (b"", b"hello", b"<html><script>", b"MZ\x90", gif.getvalue(), tiff.getvalue()):
        assert reason(content, is_photo=is_photo) == "WRONG_TYPE"
    for format in files.MIME_TYPE:
        whole = picture(format, (400, 400))
        assert reason(whole[: len(whole) // 2], is_photo=is_photo) == "DAMAGED", format
    assert reason(b"\xff\xd8" + b"0" * MAX_BYTES, is_photo=is_photo) == "TOO_LARGE"
    monkeypatch.setattr(files, "MAX_PIXELS", 100)
    assert reason(picture(), is_photo=is_photo) == "TOO_MANY_PIXELS"


def test_a_tiny_file_that_claims_to_be_huge() -> None:
    def chunk(name: bytes, data: bytes) -> bytes:
        checksum = struct.pack(">I", zlib.crc32(name + data))
        return struct.pack(">I", len(data)) + name + data + checksum

    for side in (9_000, 50_000):  # the second one is also above Pillow's own limit
        header = chunk(b"IHDR", struct.pack(">IIBBBBB", side, side, 8, 2, 0, 0, 0))
        bomb = b"\x89PNG\r\n\x1a\n" + header + chunk(b"IDAT", b"")
        assert reason(bomb, is_photo=False) == "TOO_MANY_PIXELS"


def test_broken_files_never_crash() -> None:
    chance = random.Random(1)  # noqa: S311
    for format in files.MIME_TYPE:
        whole = picture(format)
        for _ in range(200):
            broken = bytearray(whole)
            for _ in range(8):
                broken[chance.randrange(len(broken))] = chance.randrange(256)
            for is_photo in (True, False):
                with contextlib.suppress(files.FileRejectedError):
                    files.check(bytes(broken), is_photo=is_photo)
