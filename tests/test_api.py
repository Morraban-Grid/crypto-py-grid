from datetime import UTC, datetime
from decimal import Decimal

import pytest
from fastapi.testclient import TestClient

from crypto_py_grid.main import app
from crypto_py_grid.models import Price
from crypto_py_grid.service import PriceUnavailableError


class FakeService:
    def __init__(self, price=None):
        self.price = price

    async def get_price(self):
        if self.price is None:
            raise PriceUnavailableError
        return self.price


@pytest.fixture
def client():
    with TestClient(app) as client:
        app.state.price_service = FakeService()
        yield client


def test_price(client):
    app.state.price_service.price = Price(
        symbol="BTC",
        price=Decimal("48383.80"),
        source="coinbase",
        fetched_at=datetime(2026, 12, 24, 20, 45, 33, tzinfo=UTC),
    )

    response = client.get("/api/v1/price")

    assert response.status_code == 200
    assert response.json() == {
        "symbol": "BTC",
        "currency": "USD",
        "price": "48383.80",
        "source": "coinbase",
        "fetched_at": "2026-12-24T20:45:33Z",
    }


def test_price_unavailable(client):
    response = client.get("/api/v1/price")

    assert response.status_code == 503
    assert response.json() == {"detail": "Bitcoin price is temporarily unavailable"}


def test_health_does_not_need_a_price(client):
    response = client.get("/health")

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}
