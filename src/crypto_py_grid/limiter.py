"""Limits for each client: requests per minute and open streams."""

import ipaddress
import math
import time
from collections import Counter
from collections.abc import Callable

WINDOW_SECONDS = 60


class RateLimiter:
    """Counts requests in memory, in fixed windows of one minute."""

    def __init__(self, limit: int, *, clock: Callable[[], float] = time.monotonic) -> None:
        self._limit = limit  # Zero disables the limit.
        self._clock = clock
        self._window = -1
        self._counts: Counter[str] = Counter()

    def check(self, address: str) -> int | None:
        """Count a request. Return the seconds to wait if the client is over its limit."""
        if self._limit == 0:
            return None
        window, elapsed = divmod(self._clock(), WINDOW_SECONDS)
        if window != self._window:
            self._window = window
            self._counts.clear()
        client = _client_key(address)
        if self._counts[client] >= self._limit:
            return math.ceil(WINDOW_SECONDS - elapsed)
        self._counts[client] += 1
        return None


class StreamLimiter:
    """Counts the streams each client has open."""

    def __init__(self, limit: int) -> None:
        self._limit = limit  # Zero disables the limit.
        self._open: Counter[str] = Counter()

    def acquire(self, address: str) -> bool:
        """Count a new stream. Return False if the client has too many open."""
        client = _client_key(address)
        if self._limit and self._open[client] >= self._limit:
            return False
        self._open[client] += 1
        return True

    def release(self, address: str) -> None:
        """Stop counting a stream that acquire accepted."""
        client = _client_key(address)
        self._open[client] -= 1
        if not self._open[client]:
            del self._open[client]


def is_ip_address(value: str) -> bool:
    try:
        ipaddress.ip_address(value)
    except ValueError:
        return False
    return True


def _client_key(address: str) -> str:
    """Group IPv6 addresses by /64, because one user normally controls a whole /64."""
    if not is_ip_address(address):
        return address
    ip = ipaddress.ip_address(address)
    if isinstance(ip, ipaddress.IPv4Address):
        return str(ip)
    if ip.ipv4_mapped:
        return str(ip.ipv4_mapped)
    return str(ipaddress.ip_network((int(ip), 64), strict=False))
