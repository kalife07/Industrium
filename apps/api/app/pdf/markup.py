from html import escape
from string.templatelib import Template


class Html(str):
    """Text that is already safe to put in a page."""

    __slots__ = ()


def html(template: Template) -> Html:
    """html(t"<b>{name}</b>"): every value is escaped, unless it is Html itself."""
    return Html("".join(part if isinstance(part, str) else _safe(part.value) for part in template))


def _safe(value: object) -> str:
    if isinstance(value, Html):
        return value
    if isinstance(value, Template):
        return html(value)
    if isinstance(value, list):
        return "".join(_safe(item) for item in value)
    return escape(str(value))
