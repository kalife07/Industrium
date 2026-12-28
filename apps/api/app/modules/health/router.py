import asyncio
from http import HTTPStatus
from typing import Annotated, Literal

from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncEngine

from app.core.database import get_engine
from app.core.errors import ApiError, ErrorResponse

router = APIRouter(tags=["health"])


class Health(BaseModel):
    status: Literal["ok"] = "ok"


@router.get("/health", responses={HTTPStatus.SERVICE_UNAVAILABLE: {"model": ErrorResponse}})
async def get_health(engine: Annotated[AsyncEngine, Depends(get_engine)]) -> Health:
    """Public. Tells whether the API can reach its database."""
    try:
        async with asyncio.timeout(5), engine.connect() as connection:
            await connection.execute(text("SELECT 1"))
    except (OSError, TimeoutError, SQLAlchemyError) as error:
        raise ApiError(
            HTTPStatus.SERVICE_UNAVAILABLE,
            "DATABASE_UNAVAILABLE",
            "The database can't be reached.",
        ) from error
    return Health()
