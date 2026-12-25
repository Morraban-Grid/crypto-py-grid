import pytest

from crypto_py_grid.limiter import RateLimiter, StreamLimiter


@pytest.fixture
def now():
    """A clock that tests move by hand."""
    return [0.0]


def test_limits_each_client_until_the_next_window(now):
    limiter = RateLimiter(2, clock=lambda: now[0])

    assert limiter.check("192.0.2.1") is None
    assert limiter.check("192.0.2.1") is None
    now[0] = 45.5
    assert limiter.check("192.0.2.1") == 15
    assert limiter.check("192.0.2.2") is None
    now[0] = 60.0
    assert limiter.check("192.0.2.1") is None


@pytest.mark.parametrize(
    ("first", "second", "same_client"),
    [
        ("2001:db8::1", "2001:db8::ffff", True),
        ("2001:db8::1", "2001:db8:0:1::1", False),
        ("192.0.2.1", "::ffff:192.0.2.1", True),
        ("::ffff:192.0.2.1", "::ffff:192.0.2.2", False),
    ],
)
def test_groups_addresses_by_client(now, first, second, same_client):
    limiter = RateLimiter(1, clock=lambda: now[0])
    limiter.check(first)

    assert (limiter.check(second) is not None) == same_client


def test_zero_disables_the_limit(now):
    limiter = RateLimiter(0, clock=lambda: now[0])

    assert all(limiter.check("192.0.2.1") is None for _ in range(1000))


def test_limits_open_streams_for_each_client():
    limiter = StreamLimiter(2)

    assert limiter.acquire("2001:db8::1")
    assert limiter.acquire("2001:db8::2")
    assert not limiter.acquire("2001:db8::3")
    assert limiter.acquire("192.0.2.1")

    limiter.release("2001:db8::1")
    assert limiter.acquire("2001:db8::3")
    assert not limiter.acquire("2001:db8::1")


def test_zero_disables_the_stream_limit():
    limiter = StreamLimiter(0)

    assert all(limiter.acquire("192.0.2.1") for _ in range(100))
