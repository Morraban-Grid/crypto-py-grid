"""Price sources. Only this module knows the exchange response formats."""

import asyncio
from collections.abc import Callable
from dataclasses import dataclass
from decimal import Decimal
from typing import Any

import httpx

from .models import Symbol

CENT = Decimal("0.01")


class ProviderError(Exception):
    """A source did not return a usable price."""


@dataclass(frozen=True)
class Provider:
    name: str
    url: str
    extract_price: Callable[[Any], str]

    async def fetch(self, client: httpx.AsyncClient, timeout_seconds: float) -> Decimal:
        """Return the current price in US dollars, rounded to the cent."""
        try:
            # HTTPX timeouts apply to each network operation; this limits the whole call.
            async with asyncio.timeout(timeout_seconds):
                response = await client.get(self.url)
            response.raise_for_status()
            price = Decimal(self.extract_price(response.json())).quantize(CENT)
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


def _coinbase(product: str) -> Provider:
    return Provider(
        name="coinbase",
        url=f"https://api.exchange.coinbase.com/products/{product}/ticker",
        extract_price=lambda body: body["price"],
    )


def _kraken(pair: str, result_key: str) -> Provider:
    def extract_price(body: Any) -> str:
        if body["error"]:  # Kraken can report errors in a 200 response.
            raise ValueError(body["error"])
        return body["result"][result_key]["c"][0]

    return Provider(
        name="kraken",
        url=f"https://api.kraken.com/0/public/Ticker?pair={pair}",
        extract_price=extract_price,
    )


# The sources for each coin, in the order they are tried.
PROVIDERS: dict[Symbol, tuple[Provider, ...]] = {
    "BTC": (_coinbase("BTC-USD"), _kraken("XBTUSD", "XXBTZUSD")),
    "ETH": (_coinbase("ETH-USD"), _kraken("ETHUSD", "XETHZUSD")),
    "SOL": (_coinbase("SOL-USD"), _kraken("SOLUSD", "SOLUSD")),
}
