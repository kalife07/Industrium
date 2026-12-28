"""Every error leaves the API as {code, message, details}. The web app translates `code`."""

import logging
from collections.abc import Mapping
from http import HTTPStatus
from typing import Any

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import BaseModel
from starlette.exceptions import HTTPException

logger = logging.getLogger(__name__)


class ErrorResponse(BaseModel):
    code: str
    message: str
    details: dict[str, Any] = {}


class ApiError(Exception):
    def __init__(
        self,
        status: HTTPStatus,
        code: str,
        message: str,
        details: Mapping[str, Any] | None = None,
    ) -> None:
        super().__init__(code)
        self.status = status
        self.body = ErrorResponse(code=code, message=message, details=dict(details or {}))


def not_found() -> ApiError:
    """Also the answer for another organization's record, so nobody learns that it exists."""
    return ApiError(HTTPStatus.NOT_FOUND, "NOT_FOUND", "Not found.")


def conflict(code: str, message: str, **details: object) -> ApiError:
    """The record's state doesn't allow it."""
    return ApiError(HTTPStatus.CONFLICT, code, message, details)


def refused(code: str, message: str, **details: object) -> ApiError:
    """What was sent can't be used."""
    return ApiError(HTTPStatus.UNPROCESSABLE_ENTITY, code, message, details)


def invalid(field: str, code: str, **details: object) -> ApiError:
    """The same shape as when a field fails its own check."""
    return refused(
        "VALIDATION_ERROR",
        "Some fields are invalid.",
        fields=[{"field": field, "code": code}],
        **details,
    )


def _response(
    status: int, body: ErrorResponse, headers: Mapping[str, str] | None = None
) -> JSONResponse:
    return JSONResponse(body.model_dump(), status_code=status, headers=headers)


async def _api_error(_: Request, error: Exception) -> JSONResponse:
    assert isinstance(error, ApiError)  # noqa: S101
    return _response(error.status, error.body)


async def _validation_error(_: Request, error: Exception) -> JSONResponse:
    assert isinstance(error, RequestValidationError)  # noqa: S101
    # The rejected values are left out: they may be personal data.
    fields = [
        {
            "field": ".".join(str(part) for part in item["loc"][1:]) or str(item["loc"][0]),
            "code": str(item["type"]).upper(),
        }
        for item in error.errors()
    ]
    body = ErrorResponse(
        code="VALIDATION_ERROR", message="Some fields are invalid.", details={"fields": fields}
    )
    return _response(HTTPStatus.UNPROCESSABLE_ENTITY, body)


async def _http_error(_: Request, error: Exception) -> JSONResponse:
    assert isinstance(error, HTTPException)  # noqa: S101
    status = HTTPStatus(error.status_code)
    body = ErrorResponse(code=status.name, message=status.phrase)
    return _response(status, body, error.headers)


async def _unexpected_error(request: Request, error: Exception) -> JSONResponse:
    logger.error("Unhandled error on %s %s", request.method, request.url.path, exc_info=error)
    body = ErrorResponse(code="INTERNAL_ERROR", message="Something went wrong.")
    request_id = getattr(request.state, "request_id", None)
    return _response(
        HTTPStatus.INTERNAL_SERVER_ERROR,
        body,
        {"X-Request-ID": request_id} if request_id else None,
    )


def register_error_handlers(app: FastAPI) -> None:
    app.add_exception_handler(ApiError, _api_error)
    app.add_exception_handler(RequestValidationError, _validation_error)
    app.add_exception_handler(HTTPException, _http_error)
    app.add_exception_handler(Exception, _unexpected_error)
