from datetime import UTC, datetime
from decimal import Decimal

import pytest
from fastapi.testclient import TestClient

from crypto_py_grid.main import app
from crypto_py_grid.models import Price
from crypto_py_grid.service import PriceUnavailableError

PATHS = [
    ("/api/v1/price", "BTC", "Bitcoin"),
    ("/api/v1/price/BTC", "BTC", "Bitcoin"),
    ("/api/v1/price/ETH", "ETH", "Ethereum"),
    ("/api/v1/price/SOL", "SOL", "Solana"),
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
    return {symbol: FakeService() for symbol in ("BTC", "ETH", "SOL")}


@pytest.fixture
def client(services):
    with TestClient(app) as client:
        app.state.price_services = services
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


@pytest.mark.parametrize("symbol", ["DOGE", "eth"])
def test_rejects_unsupported_symbol(client, services, symbol):
    response = client.get(f"/api/v1/price/{symbol}")

    assert response.status_code == 422
    assert all(service.calls == 0 for service in services.values())


def test_health_does_not_need_a_price(client):
    response = client.get("/health")

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}
