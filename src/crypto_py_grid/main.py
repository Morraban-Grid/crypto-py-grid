"""Application setup and HTTP routes."""

from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager
from importlib.metadata import version

import httpx
from fastapi import Depends, FastAPI, HTTPException, Request, Response
from prometheus_client import CONTENT_TYPE_LATEST, generate_latest

from .config import Settings
from .limiter import RateLimiter, is_ip_address
from .metrics import HTTP_REQUESTS, REGISTRY
from .models import Error, Price, Symbol
from .providers import PROVIDERS
from .service import PriceService, PriceUnavailableError

COIN_NAMES: dict[Symbol, str] = {"BTC": "Bitcoin", "ETH": "Ethereum", "SOL": "Solana"}


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    settings = Settings()
    app.state.client_ip_header = settings.client_ip_header
    app.state.rate_limiter = RateLimiter(settings.rate_limit_per_minute)
    async with httpx.AsyncClient() as client:
        app.state.price_services = {
            symbol: PriceService(
                symbol,
                client,
                providers,
                cache_ttl_seconds=settings.cache_ttl_seconds,
                request_timeout_seconds=settings.request_timeout_seconds,
            )
            for symbol, providers in PROVIDERS.items()
        }
        yield


app = FastAPI(
    title="crypto-py-grid",
    description="The current price of Bitcoin, Ethereum and Solana in US dollars.",
    version=version("crypto-py-grid"),
    lifespan=lifespan,
)


@app.middleware("http")
async def count_responses(
    request: Request, call_next: Callable[[Request], Awaitable[Response]]
) -> Response:
    status = 500  # Kept if the route raises an unexpected error.
    try:
        response = await call_next(request)
        status = response.status_code
        return response
    finally:
        # The route template, not the raw path, so unknown URLs cannot create new series.
        route = getattr(request.scope.get("route"), "path", "unmatched")
        HTTP_REQUESTS.labels(route, status).inc()


async def limit_requests(request: Request) -> None:
    """Reject the request with 429 if its client is over the limit."""
    address = request.client.host if request.client else "unknown"
    if header := request.app.state.client_ip_header:
        forwarded = request.headers.get(header, "")
        if is_ip_address(forwarded):
            address = forwarded
    retry_after = request.app.state.rate_limiter.check(address)
    if retry_after is not None:
        raise HTTPException(429, "Too many requests", {"Retry-After": str(retry_after)})


PRICE_ROUTE = {
    "dependencies": [Depends(limit_requests)],
    "responses": {429: {"model": Error}, 503: {"model": Error}},
}


@app.get("/api/v1/price", **PRICE_ROUTE)
async def get_bitcoin_price(request: Request) -> Price:
    """Return the current price of one bitcoin in US dollars."""
    return await get_price("BTC", request)


@app.get("/api/v1/price/{symbol}", **PRICE_ROUTE)
async def get_price(symbol: Symbol, request: Request) -> Price:
    """Return the current price of one coin in US dollars."""
    try:
        return await request.app.state.price_services[symbol].get_price()
    except PriceUnavailableError as error:
        detail = f"{COIN_NAMES[symbol]} price is temporarily unavailable"
        raise HTTPException(503, detail) from error


@app.get("/metrics")
async def metrics() -> Response:
    """Report request and price source totals in Prometheus format."""
    return Response(generate_latest(REGISTRY), media_type=CONTENT_TYPE_LATEST)


@app.get("/health")
async def health() -> dict[str, str]:
    """Report that the service is running, without calling any price source."""
    return {"status": "ok"}
