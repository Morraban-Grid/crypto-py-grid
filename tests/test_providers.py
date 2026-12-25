import asyncio
from decimal import Decimal

import httpx
import pytest

from crypto_py_grid.providers import PROVIDERS, ProviderError

COINBASE, KRAKEN = PROVIDERS["BTC"]


def fetch(provider, handler, timeout_seconds=1):
    async def run():
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
            return await provider.fetch(client, timeout_seconds)

    return asyncio.run(run())


def kraken_body(price="48384.20000", error=()):
    return {"error": list(error), "result": {"XXBTZUSD": {"c": [price, "0.1"]}}}


@pytest.mark.parametrize(
    ("provider", "body", "expected"),
    [
        (COINBASE, {"price": "48383.8"}, "48383.80"),
        (KRAKEN, kraken_body(), "48384.20"),
    ],
)
def test_returns_price_in_cents(provider, body, expected):
    price = fetch(provider, lambda request: httpx.Response(200, json=body))

    assert isinstance(price, Decimal)
    assert str(price) == expected


@pytest.mark.parametrize(
    ("symbol", "product", "pair", "result_key", "expected"),
    [
        ("BTC", "BTC-USD", "XBTUSD", "XXBTZUSD", "1.23"),
        ("ETH", "ETH-USD", "ETHUSD", "XETHZUSD", "1.23"),
        ("SOL", "SOL-USD", "SOLUSD", "SOLUSD", "1.23"),
        ("XRP", "XRP-USD", "XRPUSD", "XXRPZUSD", "1.2346"),
        ("ADA", "ADA-USD", "ADAUSD", "ADAUSD", "1.23457"),
        ("DOGE", "DOGE-USD", "DOGEUSD", "XDGUSD", "1.23457"),
    ],
)
def test_each_coin_uses_its_own_market_and_decimals(symbol, product, pair, result_key, expected):
    def handler(request):
        if request.url.host == "api.exchange.coinbase.com":
            assert request.url.path == f"/products/{product}/ticker"
            return httpx.Response(200, json={"price": "1.23456789"})
        assert request.url.host == "api.kraken.com"
        assert request.url.params["pair"] == pair
        return httpx.Response(
            200, json={"error": [], "result": {result_key: {"c": ["1.23456789"]}}}
        )

    coinbase, kraken = PROVIDERS[symbol]

    assert str(fetch(coinbase, handler)) == expected
    assert str(fetch(kraken, handler)) == expected


@pytest.mark.parametrize(
    ("provider", "response"),
    [
        (COINBASE, httpx.Response(500, json={"price": "1"})),
        (COINBASE, httpx.Response(302, json={"price": "1"})),
        (COINBASE, httpx.Response(200, text="not json")),
        (COINBASE, httpx.Response(200, json=[])),
        (COINBASE, httpx.Response(200, json={})),
        (COINBASE, httpx.Response(200, json={"price": None})),
        (COINBASE, httpx.Response(200, json={"price": "abc"})),
        (COINBASE, httpx.Response(200, json={"price": "NaN"})),
        (COINBASE, httpx.Response(200, json={"price": "Infinity"})),
        (COINBASE, httpx.Response(200, json={"price": "0"})),
        (COINBASE, httpx.Response(200, json={"price": "-1"})),
        (KRAKEN, httpx.Response(200, json=kraken_body(error=["EService:Unavailable"]))),
        (KRAKEN, httpx.Response(200, json={"error": [], "result": {}})),
    ],
)
def test_rejects_unusable_response(provider, response):
    with pytest.raises(ProviderError):
        fetch(provider, lambda request: response)


def test_reports_network_error():
    def handler(request):
        raise httpx.ConnectError("no route")

    with pytest.raises(ProviderError):
        fetch(COINBASE, handler)


def test_limits_total_call_time():
    async def handler(request):
        await asyncio.sleep(5)
        return httpx.Response(200, json={"price": "1"})

    with pytest.raises(ProviderError):
        fetch(COINBASE, handler, timeout_seconds=0.01)
