"""Turns a page into a PDF with Chromium, which joins Arabic letters correctly."""

import logging
from base64 import b64encode
from functools import lru_cache
from http import HTTPStatus
from pathlib import Path
from typing import Annotated

from anyio import CapacityLimiter
from fastapi import Depends
from playwright.async_api import Error, async_playwright

from app.core.errors import ApiError
from app.pdf.markup import Html

FONTS = Path(__file__).parent / "fonts"
SECONDS = 20

logger = logging.getLogger(__name__)


@lru_cache
def font_faces() -> Html:
    """Amiri has Arabic and Latin letters. It is put in the page, so no server needs to have it."""
    faces = [
        f"@font-face{{font-family:Amiri;font-weight:{weight};"
        f"src:url(data:font/ttf;base64,{b64encode((FONTS / name).read_bytes()).decode()})}}"
        for name, weight in (("Amiri-Regular.ttf", 400), ("Amiri-Bold.ttf", 700))
    ]
    return Html("".join(faces))


class Printer:
    def __init__(self) -> None:
        self._one_at_a_time = CapacityLimiter(1)  # each browser takes over 100 MB of memory

    async def pdf(self, page: Html) -> bytes:
        """The page can't run scripts or open an address, whatever a landlord typed into it."""
        async with self._one_at_a_time:
            try:
                async with async_playwright() as playwright:
                    browser = await playwright.chromium.launch(timeout=SECONDS * 1000)
                    context = await browser.new_context(java_script_enabled=False, offline=True)
                    tab = await context.new_page()
                    await tab.set_content(page, timeout=SECONDS * 1000)
                    return await tab.pdf(prefer_css_page_size=True, print_background=True)
            except Error as error:
                # Only the first line: the rest could quote the page.
                logger.error("A PDF could not be made: %s", error.message.partition("\n")[0])
                raise ApiError(
                    HTTPStatus.SERVICE_UNAVAILABLE, "PDF_UNAVAILABLE", "The PDF can't be made."
                ) from None


@lru_cache
def get_printer() -> Printer:
    return Printer()


PdfPrinter = Annotated[Printer, Depends(get_printer)]
