# Software Design Document

**Status:** v1 (BTC) and v2 (ETH and SOL) are implemented. v3 (production) is specified
here and not yet implemented; see the [tasks](TASKS.md).

## 1. Goal

Give any HTTP client the current price of Bitcoin, Ethereum or Solana through one
predictable API, without requiring it to know which exchange the price came from.

## 2. Scope

**In scope (v1)**

- Current BTC price in USD
- Two public price sources, with automatic failover
- Short in-memory cache
- Health check and generated OpenAPI documentation
- Automated tests, linting, CI and a Docker image

**In scope (v2)**

- Current ETH and SOL prices in USD, from the same two sources
- The v1 endpoint keeps working without changes

**In scope (v3)**

- A request limit for each client
- Metrics in Prometheus format
- Public deployment on Render, over HTTPS

**Out of scope**

- Coins other than BTC, ETH and SOL, and currencies other than USD
- Price history, charts or alerts
- WebSocket or server-sent event streaming
- Authentication, a database or a user interface
- Running several instances, and dashboards or alerts built on the metrics

"Real time" means that a price is fetched on demand and is never served more than
2 seconds after it was fetched, with the default settings.

## 3. Requirements

### Functional

| ID   | Requirement                                                                |
| ---- | -------------------------------------------------------------------------- |
| FR-1 | `GET /api/v1/price` returns the price, currency, source and fetch time     |
| FR-2 | Coinbase is queried first; Kraken is queried if Coinbase fails             |
| FR-3 | If both sources fail, the API returns `503` and never an outdated price    |
| FR-4 | `GET /health` returns `200` without calling any price source               |
| FR-5 | `GET /api/v1/price/{symbol}` returns the price of `BTC`, `ETH` or `SOL`    |
| FR-6 | `GET /api/v1/price` still returns the BTC price, as in v1                  |
| FR-7 | Any other symbol returns `422` without calling any price source            |
| FR-8 | A client over its request limit gets `429` and is told when to retry       |
| FR-9 | `GET /metrics` reports requests and price source results                   |

### Non-functional

| ID    | Requirement                                                                   |
| ----- | ----------------------------------------------------------------------------- |
| NFR-1 | Prices are `Decimal`, rounded to the cent and sent as strings, never floats     |
| NFR-2 | Concurrent requests for the same coin share one upstream fetch                |
| NFR-3 | Each upstream call times out after 3 seconds, so failover takes 6 at most     |
| NFR-4 | Tests run without network access                                               |
| NFR-5 | All code, comments, documentation and commit messages are in English          |
| NFR-6 | Coins are independent: a slow or failed fetch for one never delays another    |
| NFR-7 | A client cannot avoid its limit by sending a forged IP address header         |
| NFR-8 | Metrics and application logs never contain client IP addresses                |
| NFR-9 | A commit on `main` is deployed only after CI passes                           |

## 4. Architecture

```mermaid
flowchart LR
    Client -->|HTTP| API[API routes]
    API --> Service[Price service per coin<br/>cache + failover]
    Service -->|1st| Coinbase
    Service -->|2nd| Kraken
```

| Module         | Responsibility                                             |
| -------------- | ---------------------------------------------------------- |
| `main.py`      | Create the app, manage the HTTP client, define the routes  |
| `service.py`   | Cache results, share fetches and fail over between sources |
| `providers.py` | Call each exchange and turn its response into a price      |
| `models.py`    | Define the response models                                 |
| `config.py`    | Read settings from environment variables                   |
| `limiter.py`   | Count requests per client (v3)                             |
| `metrics.py`   | Define the metrics (v3)                                    |

The app creates one price service per coin, each with its own cache and lock. All of them
share one HTTP client.

Dependencies point one way: routes, then service, then providers. Only `providers.py`
knows the exchange response formats.

```text
crypto-py-grid/
├── src/crypto_py_grid/
│   ├── __init__.py
│   ├── main.py
│   ├── service.py
│   ├── providers.py
│   ├── models.py
│   ├── config.py
│   ├── limiter.py       (v3)
│   └── metrics.py       (v3)
├── tests/
├── docs/
├── Dockerfile
├── pyproject.toml
├── render.yaml          (v3)
└── README.md
```

## 5. Detailed design

### 5.1 API contract

`GET /api/v1/price/{symbol}` accepts `BTC`, `ETH` or `SOL`, in uppercase.
`GET /api/v1/price/ETH` returns `200 OK`:

```json
{
  "symbol": "ETH",
  "currency": "USD",
  "price": "1588.11",
  "source": "coinbase",
  "fetched_at": "2026-12-25T13:50:31Z"
}
```

If every source fails, it returns `503 Service Unavailable`, naming the coin (`Bitcoin`,
`Ethereum` or `Solana`):

```json
{ "detail": "Ethereum price is temporarily unavailable" }
```

Any other symbol, including lowercase ones, returns `422 Unprocessable Content` with
FastAPI's standard validation error.

`GET /api/v1/price` is equivalent to `GET /api/v1/price/BTC`.

`GET /health` returns `200 OK`:

```json
{ "status": "ok" }
```

A client over its limit gets `429 Too Many Requests` from the price endpoints, with a
`Retry-After` header in seconds:

```json
{ "detail": "Too many requests" }
```

`GET /metrics` returns `200 OK` in the Prometheus text format.

### 5.2 Price sources

Both endpoints are public and need no API key.

| Source   | Endpoint                                                      | Price field           |
| -------- | ------------------------------------------------------------- | --------------------- |
| Coinbase | `https://api.exchange.coinbase.com/products/{product}/ticker` | `price`               |
| Kraken   | `https://api.kraken.com/0/public/Ticker?pair={pair}`          | `result.{key}.c[0]`   |

Kraken's names do not follow one pattern, so they are listed for each coin:

| Coin | Coinbase product | Kraken pair | Kraken result key |
| ---- | ---------------- | ----------- | ----------------- |
| BTC  | `BTC-USD`        | `XBTUSD`    | `XXBTZUSD`        |
| ETH  | `ETH-USD`        | `ETHUSD`    | `XETHZUSD`        |
| SOL  | `SOL-USD`        | `SOLUSD`    | `SOLUSD`          |

A source has failed if it times out, returns a non-2xx status, or sends a body without
a valid positive price. Kraken can also report errors in a `200` response, so its
`error` list must be empty.

### 5.3 Request flow

Each coin follows these steps with its own cache and lock:

1. If the cached result is younger than the TTL, use it.
2. Otherwise, take the lock and check the cache again.
3. Query Coinbase, then Kraken if needed.
4. Cache the result and release the lock.

A total failure is also cached for the TTL. Without this, requests waiting on the lock
during an outage would each retry both sources in turn.

### 5.4 Configuration

| Variable                  | Default | Meaning                                                |
| ------------------------- | ------- | ------------------------------------------------------ |
| `CACHE_TTL_SECONDS`       | `2`     | How long a result is reused                            |
| `REQUEST_TIMEOUT_SECONDS` | `3`     | Total limit per upstream call                          |
| `RATE_LIMIT_PER_MINUTE`   | `60`    | Requests per client; `0` disables the limit (v3)       |
| `CLIENT_IP_HEADER`        | empty   | Header with the client IP, set by a trusted proxy (v3) |

### 5.5 Request limit

- Requests are counted in memory, in fixed windows of one minute. All counters are
  discarded when a new window starts, so they do not accumulate.
- Only the price endpoints are limited. `/health` must always answer the platform.
- A client is an IPv4 address or an IPv6 `/64` network, because one IPv6 user normally
  controls a whole `/64`.
- The address comes from the connection unless `CLIENT_IP_HEADER` is set. That header is
  only safe if the proxy overwrites whatever value the client sent.
- `X-Forwarded-For` is not used: users report that Render keeps the values sent by the
  client. The planned header is `CF-Connecting-IP`. We found no Render documentation that
  guarantees it, so the deployment must pass a test with forged headers to be accepted.

### 5.6 Metrics

| Metric                        | Labels                       | Meaning                       |
| ----------------------------- | ---------------------------- | ----------------------------- |
| `http_requests_total`         | `route`, `status`            | Responses sent                |
| `source_requests_total`       | `source`, `symbol`, `result` | Calls to each price source    |
| `source_request_seconds`      | `source`                     | Duration of those calls       |

`route` is the route template, never the raw path, so unknown URLs cannot create new
series. The endpoint is public because it only holds totals. Values restart at zero when
the process restarts.

### 5.7 Deployment

`render.yaml` describes one free Render web service, built from the existing Dockerfile,
with `/health` as its health check. Render deploys `main` once CI passes and provides HTTPS.

Uvicorn's access log is turned off in the image, because it records client IP addresses.
The request metrics cover the same need.

The free plan stops the service after 15 minutes without traffic, and the next request
then takes about a minute. Moving to a paid plan removes this without code changes.

## 6. Design decisions

| Decision                     | Reason                                                                       |
| ---------------------------- | ---------------------------------------------------------------------------- |
| FastAPI                      | Async support, validation and OpenAPI documentation with little code         |
| Fetch on demand              | No background worker, and no upstream traffic when nobody is asking          |
| In-memory cache              | Enough for one small service; each process keeps its own copy                |
| Coinbase and Kraken          | Both quote BTC in USD; Binance's main pair is quoted in USDT, a stablecoin   |
| Fail instead of stale prices | A wrong price that looks current is worse than a clear error                 |
| One price service per coin   | Reuses the v1 cache and failover logic, and keeps coins independent          |
| Fixed list of coins          | Bounds upstream traffic, and cent rounding would distort very cheap coins    |
| Request limit in memory      | Exact for the single process this service runs; no Redis to operate          |
| Prometheus format            | Widely supported, through one small library                                  |
| Render                       | Deploys the existing Dockerfile, with a free plan that suits a small project |

## 7. Testing

- **Providers:** valid responses for every coin, timeouts, error statuses and malformed bodies
- **Service:** cache hit, cache expiry, failover, total failure, shared fetches and
  independence between coins
- **API:** response shape for every coin, the BTC default, `200`, `422` and `503` statuses,
  and health check
- **Limiter:** limit reached, new window, separate clients, IPv6 networks, limit disabled
- **Metrics:** totals after successes and failures, and no series for unknown URLs
- **Deployment:** live prices over HTTPS, and `429` despite forged IP address headers

Upstream HTTP calls are mocked. A manual smoke test covers the live sources before release.
