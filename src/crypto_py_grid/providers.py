"""Price sources. Only this module knows the exchange response formats."""

import asyncio
from collections.abc import Callable
from dataclasses import dataclass
from decimal import Decimal
from typing import Any

import httpx

from .models import Symbol


class ProviderError(Exception):
    """A source did not return a usable price."""


@dataclass(frozen=True)
class Provider:
    name: str
    url: str
    decimals: int
    extract_price: Callable[[Any], str]

    async def fetch(self, client: httpx.AsyncClient, timeout_seconds: float) -> Decimal:
        """Return the current price in US dollars, rounded to the coin's decimals."""
        try:
            # HTTPX timeouts apply to each network operation; this limits the whole call.
            async with asyncio.timeout(timeout_seconds):
                response = await client.get(self.url)
            response.raise_for_status()
            step = Decimal(1).scaleb(-self.decimals)
            price = Decimal(self.extract_price(response.json())).quantize(step)
            if price <= 0:
                raise ValueError("price is not positive")
        except (
            httpx.HTTPError,
            TimeoutError,
            LookupError,
            TypeError,
            ValueError,
            ArithmeticError,
        ) as error:
            raise ProviderError(f"{self.name}: {error!r}") from error
        return price


def _coinbase(product: str, decimals: int) -> Provider:
    return Provider(
        name="coinbase",
        url=f"https://api.exchange.coinbase.com/products/{product}/ticker",
        decimals=decimals,
        extract_price=lambda body: body["price"],
    )


def _kraken(pair: str, result_key: str, decimals: int) -> Provider:
    def extract_price(body: Any) -> str:
        if body["error"]:  # Kraken can report errors in a 200 response.
            raise ValueError(body["error"])
        return body["result"][result_key]["c"][0]

    return Provider(
        name="kraken",
        url=f"https://api.kraken.com/0/public/Ticker?pair={pair}",
        decimals=decimals,
        extract_price=extract_price,
    )


def _sources(product: str, pair: str, result_key: str, *, decimals: int) -> tuple[Provider, ...]:
    """Return the sources for one coin, in the order they are tried."""
    return (_coinbase(product, decimals), _kraken(pair, result_key, decimals))


PROVIDERS: dict[Symbol, tuple[Provider, ...]] = {
    "BTC": _sources("BTC-USD", "XBTUSD", "XXBTZUSD", decimals=2),
    "ETH": _sources("ETH-USD", "ETHUSD", "XETHZUSD", decimals=2),
    "SOL": _sources("SOL-USD", "SOLUSD", "SOLUSD", decimals=2),
    "XRP": _sources("XRP-USD", "XRPUSD", "XXRPZUSD", decimals=4),
    "ADA": _sources("ADA-USD", "ADAUSD", "ADAUSD", decimals=5),
    "DOGE": _sources("DOGE-USD", "DOGEUSD", "XDGUSD", decimals=5),
}
