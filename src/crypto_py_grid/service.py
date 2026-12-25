"""Price lookup with a short cache, shared fetches and failover."""

import asyncio
import logging
import time
from collections.abc import Callable, Sequence
from datetime import UTC, datetime

import httpx

from .metrics import SOURCE_REQUESTS, SOURCE_SECONDS
from .models import Price, Symbol
from .providers import Provider, ProviderError

logger = logging.getLogger(__name__)


class PriceUnavailableError(Exception):
    """Every price source failed."""


class PriceService:
    """Looks up the price of one coin, with its own cache and lock."""

    def __init__(
        self,
        symbol: Symbol,
        client: httpx.AsyncClient,
        providers: Sequence[Provider],
        *,
        cache_ttl_seconds: float,
        request_timeout_seconds: float,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self._symbol = symbol
        self._client = client
        self._providers = providers
        self._ttl = cache_ttl_seconds
        self._timeout = request_timeout_seconds
        self._clock = clock
        self._lock = asyncio.Lock()
        self._cached: Price | None = None  # None after a total failure, which is cached too.
        self._expires_at = float("-inf")

    async def get_price(self) -> Price:
        """Return the current price, or raise PriceUnavailableError."""
        if self._is_expired():
            async with self._lock:
                # Another request may have refreshed the cache while this one waited.
                if self._is_expired():
                    self._cached = await self._fetch()
                    self._expires_at = self._clock() + self._ttl
        if self._cached is None:
            raise PriceUnavailableError
        return self._cached

    def _is_expired(self) -> bool:
        return self._clock() >= self._expires_at

    async def _fetch(self) -> Price | None:
        for provider in self._providers:
            try:
                with SOURCE_SECONDS.labels(provider.name).time():
                    amount = await provider.fetch(self._client, self._timeout)
            except ProviderError as error:
                SOURCE_REQUESTS.labels(provider.name, self._symbol, "failure").inc()
                logger.warning("%s price source failed: %s", self._symbol, error)
            else:
                SOURCE_REQUESTS.labels(provider.name, self._symbol, "success").inc()
                fetched_at = datetime.now(UTC).replace(microsecond=0)
                return Price(
                    symbol=self._symbol,
                    price=amount,
                    source=provider.name,
                    fetched_at=fetched_at,
                )
        return None
