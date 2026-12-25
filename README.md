# crypto-py-grid

A small, elegant REST API that returns the current price of major
cryptocurrencies in US dollars.

## At a glance

| Endpoint                      | Purpose                              |
| ----------------------------- | ------------------------------------ |
| `GET /api/v1/price/{symbol}`  | Current price of one coin in USD     |
| `GET /api/v1/price`           | Same as `/api/v1/price/BTC`          |
| `GET /api/v1/stream/{symbol}` | The same price as a stream of events |
| `GET /health`                 | Liveness check                       |
| `GET /metrics`                | Totals in Prometheus format          |
| `GET /docs`                   | Interactive API documentation        |

```json
{
  "symbol": "ETH",
  "currency": "USD",
  "price": "1588.11",
  "source": "coinbase",
  "fetched_at": "2026-12-25T13:50:31Z"
}
```

| Symbol | Coin     | Decimals |
| ------ | -------- | -------- |
| `BTC`  | Bitcoin  | 2        |
| `ETH`  | Ethereum | 2        |
| `SOL`  | Solana   | 2        |
| `XRP`  | XRP      | 4        |
| `ADA`  | Cardano  | 5        |
| `DOGE` | Dogecoin | 5        |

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

Then request a price:

```bash
curl http://localhost:8000/api/v1/price/ETH
```

## How it works

Prices come from Coinbase, or from Kraken if Coinbase fails. Each coin's
result is reused for 2 seconds. If both sources fail, the API returns `503` instead of an
outdated price. Symbols are uppercase, and any other symbol returns `422`.

Each client can request 60 prices per minute. Over that limit, the API returns `429` with
a `Retry-After` header.

## Streaming

`GET /api/v1/stream/{symbol}` sends the price at once and then every 5 seconds, as
[server-sent events](https://developer.mozilla.org/en-US/docs/Web/API/Server-sent_events):

```bash
curl -N http://localhost:8000/api/v1/stream/ETH
```

```text
event: price
data: {"symbol":"ETH","currency":"USD","price":"1575.80","source":"coinbase","fetched_at":"2026-12-25T15:04:54Z"}
```

If both sources fail, the stream sends an `unavailable` event and stays open. Each client can
keep 5 streams open, and opening one counts as a price request.

## Configuration

| Variable                  | Default | Meaning                                           |
| ------------------------- | ------- | ------------------------------------------------- |
| `CACHE_TTL_SECONDS`       | `2`     | How long a result is reused                       |
| `REQUEST_TIMEOUT_SECONDS` | `3`     | Total limit per upstream call                     |
| `RATE_LIMIT_PER_MINUTE`   | `60`    | Price requests per client; `0` disables the limit |
| `STREAM_INTERVAL_SECONDS` | `5`     | Time between stream events, from 1 to 60          |
| `STREAMS_PER_CLIENT`      | `5`     | Open streams per client; `0` disables the limit   |
| `CLIENT_IP_HEADER`        | empty   | Header with the client IP, set by a trusted proxy |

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
