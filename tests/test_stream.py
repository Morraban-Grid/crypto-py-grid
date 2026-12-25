import asyncio
import json
from contextlib import asynccontextmanager
from datetime import UTC, datetime
from decimal import Decimal

import pytest

from crypto_py_grid.limiter import RateLimiter, StreamLimiter
from crypto_py_grid.main import app
from crypto_py_grid.metrics import REGISTRY
from crypto_py_grid.models import Price
from crypto_py_grid.service import PriceUnavailableError

PRICE = Price(
    symbol="ETH",
    price=Decimal("1575.80"),
    source="coinbase",
    fetched_at=datetime(2026, 12, 25, 15, 4, 54, tzinfo=UTC),
)
PRICE_EVENT = (
    "price",
    {
        "symbol": "ETH",
        "currency": "USD",
        "price": "1575.80",
        "source": "coinbase",
        "fetched_at": "2026-12-25T15:04:54Z",
    },
)
UNAVAILABLE_EVENT = ("unavailable", {"detail": "Ethereum price is temporarily unavailable"})


class FakeService:
    """Returns the given results in order, then repeats the last one."""

    def __init__(self, *results):
        self.results = list(results)

    async def get_price(self):
        result = self.results.pop(0) if len(self.results) > 1 else self.results[0]
        if result is None:
            raise PriceUnavailableError
        return result


class Connection:
    """One client connection. The standard test client cannot read endless responses."""

    def __init__(self):
        self.messages = asyncio.Queue()
        self.disconnected = asyncio.Event()

    async def receive(self):
        await self.disconnected.wait()
        return {"type": "http.disconnect"}

    async def start(self):
        message = await self.messages.get()
        self.status = message["status"]
        self.headers = dict(message["headers"])

    async def event(self):
        text = (await self.messages.get())["body"].decode()
        name, data = text.strip().split("\n")
        return name.removeprefix("event: "), json.loads(data.removeprefix("data: "))


@asynccontextmanager
async def connect(symbol="ETH"):
    path = f"/api/v1/stream/{symbol}"
    scope = {
        "type": "http",
        "asgi": {"version": "3.0"},
        "http_version": "1.1",
        "method": "GET",
        "scheme": "http",
        "path": path,
        "raw_path": path.encode(),
        "query_string": b"",
        "headers": [],
        "client": ("192.0.2.1", 1234),
        "server": ("test", 80),
    }
    connection = Connection()
    task = asyncio.create_task(app(scope, connection.receive, connection.messages.put))
    try:
        await connection.start()
        yield connection
    finally:
        connection.disconnected.set()
        await task


def run(test):
    async def limited():
        async with asyncio.timeout(5):
            await test()

    asyncio.run(limited())


@pytest.fixture(autouse=True)
def state():
    app.state.price_services = {"ETH": FakeService(PRICE)}
    app.state.client_ip_header = ""
    app.state.rate_limiter = RateLimiter(0)
    app.state.stream_limiter = StreamLimiter(2)
    app.state.stream_interval_seconds = 0.01


def open_streams():
    return REGISTRY.get_sample_value("open_streams", {"symbol": "ETH"}) or 0


def test_sends_the_price_at_once():
    app.state.stream_interval_seconds = 60

    async def test():
        async with connect() as stream:
            assert stream.status == 200
            assert stream.headers[b"content-type"].startswith(b"text/event-stream")
            assert await stream.event() == PRICE_EVENT

    run(test)


def test_streams_low_prices_with_all_their_decimals():
    price = PRICE.model_copy(update={"symbol": "DOGE", "price": Decimal("0.04966")})
    app.state.price_services["DOGE"] = FakeService(price)

    async def test():
        async with connect("DOGE") as stream:
            _, data = await stream.event()
            assert (data["symbol"], data["price"]) == ("DOGE", "0.04966")

    run(test)


def test_reports_a_failure_and_recovers():
    app.state.price_services["ETH"] = FakeService(PRICE, None, PRICE)

    async def test():
        async with connect() as stream:
            events = [await stream.event() for _ in range(3)]
            assert events == [PRICE_EVENT, UNAVAILABLE_EVENT, PRICE_EVENT]

    run(test)


def test_limits_streams_until_one_disconnects():
    async def test():
        async with connect() as first:
            await first.event()
            async with connect() as second:
                await second.event()
                assert open_streams() == 2
                async with connect() as third:
                    assert third.status == 429
                    body = (await third.messages.get())["body"]
                    assert json.loads(body) == {"detail": "Too many open streams"}
            assert open_streams() == 1
            async with connect() as fourth:
                assert fourth.status == 200
        assert open_streams() == 0

    run(test)


def test_opening_a_stream_counts_as_one_request():
    app.state.rate_limiter = RateLimiter(1)

    async def test():
        async with connect() as first:
            events = [await first.event() for _ in range(3)]
            assert events == [PRICE_EVENT] * 3
            async with connect() as second:
                assert second.status == 429
                assert b"retry-after" in second.headers

    run(test)


@pytest.mark.parametrize("symbol", ["LTC", "eth"])
def test_rejects_unsupported_symbol(symbol):
    async def test():
        async with connect(symbol) as stream:
            assert stream.status == 422
        assert open_streams() == 0

    run(test)
