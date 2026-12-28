import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy.ext.asyncio import create_async_engine

from app.core.database import get_engine


@pytest.mark.db
def test_health_reaches_the_database(client: TestClient) -> None:
    response = client.get("/api/v1/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_health_reports_an_unreachable_database(app: FastAPI, client: TestClient) -> None:
    # Port 1 is never a database.
    unreachable = create_async_engine("postgresql+asyncpg://nobody@127.0.0.1:1/none")
    app.dependency_overrides[get_engine] = lambda: unreachable

    response = client.get("/api/v1/health")
    assert response.status_code == 503
    assert response.json()["code"] == "DATABASE_UNAVAILABLE"
