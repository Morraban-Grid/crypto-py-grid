import asyncio

import httpx
import pytest

from crypto_py_grid.providers import PROVIDERS
from crypto_py_grid.service import PriceService, PriceUnavailableError

COINBASE, KRAKEN = PROVIDERS["BTC"]


class Exchanges:
    """Fake exchanges that record calls and can be switched off by host name."""

    def __init__(self):
        self.calls = []
        self.down = set()

    async def __call__(self, request):
        host = request.url.host
        self.calls.append(host)
        await asyncio.sleep(0)  # Let concurrent requests interleave.
        if host in self.down:
            return httpx.Response(500)
        if host == COINBASE_HOST:
            return httpx.Response(200, json={"price": "100.00"})
        return httpx.Response(200, json={"error": [], "result": {"XXBTZUSD": {"c": ["200.0"]}}})


COINBASE_HOST = httpx.URL(COINBASE.url).host
KRAKEN_HOST = httpx.URL(KRAKEN.url).host


@pytest.fixture
def exchanges():
    return Exchanges()


@pytest.fixture
def now():
    """A clock that tests move by hand."""
    return [0.0]


@pytest.fixture
def service(exchanges, now):
    return PriceService(
        httpx.AsyncClient(transport=httpx.MockTransport(exchanges)),
        [COINBASE, KRAKEN],
        cache_ttl_seconds=2,
        request_timeout_seconds=1,
        clock=lambda: now[0],
    )


def test_reuses_price_until_it_expires(service, exchanges, now):
    async def run():
        await service.get_price()
        now[0] = 1.9
        await service.get_price()
        assert exchanges.calls == [COINBASE_HOST]
        now[0] = 2.0
        await service.get_price()
        assert exchanges.calls == [COINBASE_HOST] * 2

    asyncio.run(run())


def test_falls_back_to_kraken(service, exchanges):
    exchanges.down = {COINBASE_HOST}

    price = asyncio.run(service.get_price())

    assert (price.source, str(price.price)) == ("kraken", "200.00")
    assert exchanges.calls == [COINBASE_HOST, KRAKEN_HOST]


def test_never_serves_an_expired_price(service, exchanges, now):
    async def run():
        await service.get_price()
        now[0] = 2.0
        exchanges.down = {COINBASE_HOST, KRAKEN_HOST}
        with pytest.raises(PriceUnavailableError):
            await service.get_price()

        exchanges.down = set()
        now[0] = 4.0
        assert (await service.get_price()).source == "coinbase"

    asyncio.run(run())


@pytest.mark.parametrize("down", [set(), {COINBASE_HOST, KRAKEN_HOST}])
def test_concurrent_requests_share_one_result(service, exchanges, down):
    exchanges.down = down

    async def run():
        return await asyncio.gather(
            *(service.get_price() for _ in range(20)), return_exceptions=True
        )

    results = asyncio.run(run())

    assert len(exchanges.calls) == (2 if down else 1)
    assert all(isinstance(result, PriceUnavailableError) == bool(down) for result in results)
