from uuid import UUID

from fastapi import FastAPI
from fastapi.testclient import TestClient
from pydantic import BaseModel


class Body(BaseModel):
    amount: int


def test_unknown_path_uses_the_error_format(client: TestClient) -> None:
    response = client.get("/api/v1/nothing-here")
    assert response.status_code == 404
    assert response.json() == {"code": "NOT_FOUND", "message": "Not Found", "details": {}}


def test_validation_error_names_the_field_but_not_the_value(
    app: FastAPI, client: TestClient
) -> None:
    @app.post("/test")
    def create(body: Body) -> None: ...

    response = client.post("/test", json={"amount": "private-value"})
    assert response.status_code == 422
    assert response.json()["code"] == "VALIDATION_ERROR"
    assert response.json()["details"]["fields"][0]["field"] == "amount"
    assert "private-value" not in response.text


def test_unexpected_error_reveals_nothing(app: FastAPI, client: TestClient) -> None:
    @app.get("/test")
    def fail() -> None:
        raise RuntimeError("secret detail")

    response = client.get("/test")
    assert response.status_code == 500
    assert response.json()["code"] == "INTERNAL_ERROR"
    assert "secret detail" not in response.text
    UUID(response.headers["X-Request-ID"])


def test_each_response_has_its_own_request_id(client: TestClient) -> None:
    ids = {client.get("/api/v1/nothing-here").headers["X-Request-ID"] for _ in range(2)}
    assert len(ids) == 2
