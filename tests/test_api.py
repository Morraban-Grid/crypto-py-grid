from datetime import UTC, datetime
from decimal import Decimal

import pytest
from fastapi.testclient import TestClient

from crypto_py_grid.limiter import RateLimiter
from crypto_py_grid.main import app
from crypto_py_grid.metrics import REGISTRY
from crypto_py_grid.models import Price
from crypto_py_grid.providers import PROVIDERS
from crypto_py_grid.service import PriceUnavailableError

PATHS = [
    ("/api/v1/price", "BTC", "Bitcoin"),
    ("/api/v1/price/BTC", "BTC", "Bitcoin"),
    ("/api/v1/price/ETH", "ETH", "Ethereum"),
    ("/api/v1/price/SOL", "SOL", "Solana"),
    ("/api/v1/price/XRP", "XRP", "XRP"),
    ("/api/v1/price/ADA", "ADA", "Cardano"),
    ("/api/v1/price/DOGE", "DOGE", "Dogecoin"),
]


class FakeService:
    def __init__(self):
        self.price = None
        self.calls = 0

    async def get_price(self):
        self.calls += 1
        if self.price is None:
            raise PriceUnavailableError
        return self.price


@pytest.fixture
def services():
    return {symbol: FakeService() for symbol in PROVIDERS}


@pytest.fixture
def client(services):
    with TestClient(app) as client:
        app.state.price_services = services
        app.state.rate_limiter = RateLimiter(2)
        app.state.client_ip_header = ""
        yield client


@pytest.mark.parametrize(("path", "symbol", "name"), PATHS)
def test_price(client, services, path, symbol, name):
    services[symbol].price = Price(
        symbol=symbol,
        price=Decimal("48383.80"),
        source="coinbase",
        fetched_at=datetime(2026, 12, 24, 20, 45, 33, tzinfo=UTC),
    )

    response = client.get(path)

    assert response.status_code == 200
    assert response.json() == {
        "symbol": symbol,
        "currency": "USD",
        "price": "48383.80",
        "source": "coinbase",
        "fetched_at": "2026-12-24T20:45:33Z",
    }


@pytest.mark.parametrize(("path", "symbol", "name"), PATHS)
def test_price_unavailable(client, path, symbol, name):
    response = client.get(path)

    assert response.status_code == 503
    assert response.json() == {"detail": f"{name} price is temporarily unavailable"}


@pytest.mark.parametrize("symbol", ["LTC", "eth"])
def test_rejects_unsupported_symbol(client, services, symbol):
    response = client.get(f"/api/v1/price/{symbol}")

    assert response.status_code == 422
    assert all(service.calls == 0 for service in services.values())


def test_health_does_not_need_a_price(client):
    response = client.get("/health")

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_limits_price_requests_but_not_health(client):
    client.get("/api/v1/price")
    client.get("/api/v1/price/ETH")

    response = client.get("/api/v1/price/SOL")

    assert response.status_code == 429
    assert response.json() == {"detail": "Too many requests"}
    assert 1 <= int(response.headers["Retry-After"]) <= 60
    assert client.get("/health").status_code == 200


def statuses(client, header, values):
    return [client.get("/api/v1/price", headers={header: v}).status_code for v in values]


def test_ignores_ip_headers_by_default(client):
    addresses = ["192.0.2.1", "192.0.2.2", "192.0.2.3"]

    assert statuses(client, "X-Forwarded-For", addresses) == [503, 503, 429]


def test_uses_the_configured_ip_header(client):
    app.state.client_ip_header = "CF-Connecting-IP"
    addresses = ["192.0.2.1", "192.0.2.1", "192.0.2.1", "192.0.2.2"]

    assert statuses(client, "CF-Connecting-IP", addresses) == [503, 503, 429, 503]


def test_invalid_ip_headers_share_the_connection_limit(client):
    app.state.client_ip_header = "CF-Connecting-IP"

    assert statuses(client, "CF-Connecting-IP", ["a", "b", "c"]) == [503, 503, 429]


def responses_counted(route, status):
    labels = {"route": route, "status": status}
    return REGISTRY.get_sample_value("http_requests_total", labels) or 0


@pytest.mark.parametrize(
    ("path", "route", "status"),
    [
        ("/health", "/health", "200"),
        ("/api/v1/price/ETH", "/api/v1/price/{symbol}", "503"),
        ("/api/v1/price/LTC", "/api/v1/price/{symbol}", "422"),
        ("/some/unknown/url", "unmatched", "404"),
    ],
)
def test_counts_responses_by_route_template(client, path, route, status):
    before = responses_counted(route, status)

    client.get(path)

    assert responses_counted(route, status) == before + 1
    metrics = client.get("/metrics")
    assert metrics.status_code == 200
    assert metrics.headers["Content-Type"].startswith("text/plain")
    assert f'route="{route}"' in metrics.text
    assert "LTC" not in metrics.text
    assert "/some/unknown/url" not in metrics.text
    assert "testclient" not in metrics.text


def test_counts_unexpected_errors(client, services):
    del services["SOL"]
    before = responses_counted("/api/v1/price/{symbol}", "500")

    with pytest.raises(KeyError):
        client.get("/api/v1/price/SOL")

    assert responses_counted("/api/v1/price/{symbol}", "500") == before + 1
