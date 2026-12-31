from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import APIRouter, FastAPI
from fastapi.routing import APIRoute

from app.core.database import get_engine
from app.core.errors import register_error_handlers
from app.core.request_id import RequestIdMiddleware
from app.core.storage import get_storage
from app.modules.accounts.router import router as accounts_router
from app.modules.dashboard.router import router as dashboard_router
from app.modules.documents.router import router as documents_router
from app.modules.exchange_rates.router import router as exchange_rates_router
from app.modules.health.router import router as health_router
from app.modules.leases.router import router as leases_router
from app.modules.organizations.router import router as organizations_router
from app.modules.payments.router import router as payments_router
from app.modules.properties.router import router as properties_router
from app.modules.tenants.router import router as tenants_router
from app.modules.utilities.router import router as utilities_router

ROUTERS = [
    health_router,
    accounts_router,
    organizations_router,
    dashboard_router,
    properties_router,
    tenants_router,
    leases_router,
    payments_router,
    exchange_rates_router,
    documents_router,
    utilities_router,
]


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    yield
    if get_engine.cache_info().currsize:  # only if a request used the database
        await get_engine().dispose()
    if get_storage.cache_info().currsize:
        await get_storage().close()


def _operation_id(route: APIRoute) -> str:
    return route.name


def create_app() -> FastAPI:
    app = FastAPI(
        title="Industrium API",
        version="1",
        docs_url="/api/docs",
        redoc_url=None,
        openapi_url="/api/openapi.json",
        generate_unique_id_function=_operation_id,
        lifespan=lifespan,
    )
    app.add_middleware(RequestIdMiddleware)
    register_error_handlers(app)

    v1 = APIRouter(prefix="/api/v1")
    for router in ROUTERS:
        v1.include_router(router)
    app.include_router(v1)
    return app


app = create_app()
