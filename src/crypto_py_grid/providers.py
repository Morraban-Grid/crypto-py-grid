"""Price sources. Only this module knows the exchange response formats."""

import asyncio
from collections.abc import Callable
from dataclasses import dataclass
from decimal import Decimal
from typing import Any

import httpx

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


def _coinbase_price(body: Any) -> str:
    return body["price"]


def _kraken_price(body: Any) -> str:
    if body["error"]:  # Kraken can report errors in a 200 response.
        raise ValueError(body["error"])
    return body["result"]["XXBTZUSD"]["c"][0]


COINBASE = Provider(
    name="coinbase",
    url="https://api.exchange.coinbase.com/products/BTC-USD/ticker",
    extract_price=_coinbase_price,
)
KRAKEN = Provider(
    name="kraken",
    url="https://api.kraken.com/0/public/Ticker?pair=XBTUSD",
    extract_price=_kraken_price,
)
