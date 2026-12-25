"""Application setup and HTTP routes."""

import asyncio
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager
from importlib.metadata import version

import httpx
from fastapi import Depends, FastAPI, HTTPException, Request, Response
from fastapi.sse import EventSourceResponse, ServerSentEvent
from prometheus_client import CONTENT_TYPE_LATEST, generate_latest

from .config import Settings
from .limiter import RateLimiter, StreamLimiter, is_ip_address
from .metrics import HTTP_REQUESTS, OPEN_STREAMS, REGISTRY
from .models import Error, Price, Symbol
from .providers import PROVIDERS
from .service import PriceService, PriceUnavailableError

COIN_NAMES: dict[Symbol, str] = {
    "BTC": "Bitcoin",
    "ETH": "Ethereum",
    "SOL": "Solana",
    "XRP": "XRP",
    "ADA": "Cardano",
    "DOGE": "Dogecoin",
}


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    settings = Settings()
    app.state.client_ip_header = settings.client_ip_header
    app.state.rate_limiter = RateLimiter(settings.rate_limit_per_minute)
    app.state.stream_limiter = StreamLimiter(settings.streams_per_client)
    app.state.stream_interval_seconds = settings.stream_interval_seconds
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
    description="The current price of major cryptocurrencies in US dollars.",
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


def client_address(request: Request) -> str:
    if header := request.app.state.client_ip_header:
        forwarded = request.headers.get(header, "")
        if is_ip_address(forwarded):
            return forwarded
    return request.client.host if request.client else "unknown"


async def limit_requests(request: Request) -> None:
    """Reject the request with 429 if its client is over the limit."""
    retry_after = request.app.state.rate_limiter.check(client_address(request))
    if retry_after is not None:
        raise HTTPException(429, "Too many requests", {"Retry-After": str(retry_after)})


async def limit_streams(symbol: Symbol, request: Request) -> AsyncIterator[None]:
    """Count the stream until it ends, or reject it with 429 if its client has too many."""
    address = client_address(request)
    limiter = request.app.state.stream_limiter
    if not limiter.acquire(address):
        raise HTTPException(429, "Too many open streams")
    try:
        with OPEN_STREAMS.labels(symbol).track_inprogress():
            yield
    finally:
        limiter.release(address)


def unavailable_detail(symbol: Symbol) -> str:
    return f"{COIN_NAMES[symbol]} price is temporarily unavailable"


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
        raise HTTPException(503, unavailable_detail(symbol)) from error


@app.get(
    "/api/v1/stream/{symbol}",
    response_class=EventSourceResponse,
    dependencies=[Depends(limit_requests), Depends(limit_streams)],
    responses={429: {"model": Error}},
)
async def stream_price(symbol: Symbol, request: Request) -> AsyncIterator[ServerSentEvent]:
    """Send the current price of one coin at once, and then at a fixed interval."""
    service = request.app.state.price_services[symbol]
    while True:
        try:
            event = ServerSentEvent(event="price", data=await service.get_price())
        except PriceUnavailableError:
            detail = unavailable_detail(symbol)
            event = ServerSentEvent(event="unavailable", data=Error(detail=detail))
        yield event
        await asyncio.sleep(request.app.state.stream_interval_seconds)


@app.get("/metrics")
async def metrics() -> Response:
    """Report request and price source totals in Prometheus format."""
    return Response(generate_latest(REGISTRY), media_type=CONTENT_TYPE_LATEST)


@app.get("/health")
async def health() -> dict[str, str]:
    """Report that the service is running, without calling any price source."""
    return {"status": "ok"}
