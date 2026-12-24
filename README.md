# crypto-py-grid

A small, elegant REST API that returns the current price of Bitcoin in US dollars.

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

## Quick start

With Docker:

```bash
docker build -t crypto-py-grid .
docker run --rm -p 8000:8000 crypto-py-grid
```

Or with Python:

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -e .
uvicorn crypto_py_grid.main:app
```

Then request the price:

```bash
curl http://localhost:8000/api/v1/price
```

## How it works

Prices come from Coinbase, or from Kraken if Coinbase fails. Each result is reused for
2 seconds. If both sources fail, the API returns `503` instead of an outdated price.

| Variable                  | Default | Meaning                       |
| ------------------------- | ------- | ----------------------------- |
| `CACHE_TTL_SECONDS`       | `2`     | How long a result is reused   |
| `REQUEST_TIMEOUT_SECONDS` | `3`     | Total limit per upstream call |

## Development

Installing the development tools requires pip 25.1 or later.

```bash
pip install -e . --group dev
ruff check . && ruff format --check .
pytest
```

## Documentation

- [Software design document](docs/SDD.md): scope, requirements, architecture and design
- [Tasks](docs/TASKS.md): implementation plan
