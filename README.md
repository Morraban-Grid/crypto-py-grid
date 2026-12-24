# crypto-py-grid

A small, elegant REST API that returns the current price of Bitcoin in US dollars.

> **Status:** design phase. The API is specified but not implemented yet.

## At a glance

| Endpoint            | Purpose                       |
| ------------------- | ----------------------------- |
| `GET /api/v1/price` | Current BTC price in USD      |
| `GET /health`       | Liveness check                |
| `GET /docs`         | Interactive API documentation |

```json
{
  "symbol": "BTC",
  "currency": "USD",
  "price": "48383.79",
  "source": "coinbase",
  "fetched_at": "2026-12-24T20:45:33Z"
}
```

**Stack:** Python 3.12+, FastAPI, HTTPX. No database and no API keys.

## Documentation

- [Software design document](docs/SDD.md): scope, requirements, architecture and design
- [Tasks](docs/TASKS.md): implementation plan
