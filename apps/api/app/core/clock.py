from datetime import date, datetime
from typing import Annotated
from zoneinfo import ZoneInfo

from fastapi import Depends

BEIRUT = ZoneInfo("Asia/Beirut")


def today() -> date:
    """In this app "today" always means today in Beirut."""
    return datetime.now(BEIRUT).date()


# A dependency, so tests can choose the day.
Today = Annotated[date, Depends(today)]
