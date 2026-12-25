# Software Design Document

**Status:** v1 (BTC) and v2 (ETH and SOL) are implemented. v3 (limits and
metrics) is implemented and released as 1.0.0. v4 (streaming) is
implemented as 1.1.0. v5 (XRP, ADA and DOGE) is specified here and not yet implemented; see
the [tasks](TASKS.md).

## 1. Goal

Give any HTTP client the current price of a few major coins through one predictable API,
without requiring it to know which exchange the price came from.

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

**In scope (v4)**

- A stream of prices for each coin, as server-sent events (SSE)
- A limit on the streams each client keeps open

**In scope (v5)**

- Current XRP, ADA and DOGE prices in USD, with streams, from the same two sources
- More decimals for coins worth less than a dollar
- BTC, ETH and SOL prices keep their two decimals

**Out of scope**

- Coins other than BTC, ETH, SOL, XRP, ADA and DOGE, and currencies other than USD
- Price history, charts or alerts
- WebSocket streaming, and several coins in one stream
- Access from web pages on other origins (CORS)
- Authentication, a database or a user interface
- Public deployment, running several instances, and dashboards or alerts built on the metrics

"Real time" means that a price is fetched on demand and is never served more than
2 seconds after it was fetched, with the default settings.

## 3. Requirements

### Functional

| ID    | Requirement                                                                     |
| ----- | ------------------------------------------------------------------------------- |
| FR-1  | `GET /api/v1/price` returns the price, currency, source and fetch time          |
| FR-2  | Coinbase is queried first; Kraken is queried if Coinbase fails                  |
| FR-3  | If both sources fail, the API returns `503` and never an outdated price         |
| FR-4  | `GET /health` returns `200` without calling any price source                    |
| FR-5  | `GET /api/v1/price/{symbol}` returns the price of any supported coin            |
| FR-6  | `GET /api/v1/price` still returns the BTC price, as in v1                       |
| FR-7  | Any other symbol returns `422` without calling any price source                 |
| FR-8  | A client over its request limit gets `429` and is told when to retry            |
| FR-9  | `GET /metrics` reports requests and price source results                        |
| FR-10 | `GET /api/v1/stream/{symbol}` sends the price at once, then at a fixed interval |
| FR-11 | If both sources fail, the stream reports it and stays open                      |
| FR-12 | A client with too many open streams gets `429`                                  |

### Non-functional

| ID     | Requirement                                                                                          |
| ------ | ---------------------------------------------------------------------------------------------------- |
| NFR-1  | Prices are `Decimal`, rounded to each coin's decimals and sent as strings, never floats              |
| NFR-2  | Concurrent requests for the same coin share one upstream fetch                                       |
| NFR-3  | Each upstream call times out after 3 seconds, so failover takes 6 at most                            |
| NFR-4  | Tests run without network access                                                                     |
| NFR-5  | All code, comments, documentation and commit messages are in English                                 |
| NFR-6  | Coins are independent: a slow or failed fetch for one never delays another                           |
| NFR-7  | A client cannot avoid its limit by sending a forged IP address header                                |
| NFR-8  | Metrics and application logs never contain client IP addresses                                       |
| NFR-9  | Streams use the price service, so more streams do not mean more upstream calls than its cache allows |
| NFR-10 | A closed stream frees its place, and open streams delay shutdown by 5 seconds at most                |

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
| `limiter.py`   | Count requests per client                                  |
| `metrics.py`   | Define the metrics                                         |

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
│   ├── limiter.py
│   └── metrics.py
├── tests/
├── docs/
├── Dockerfile
├── pyproject.toml
└── README.md
```

## 5. Detailed design

### 5.1 API contract

`GET /api/v1/price/{symbol}` accepts `BTC`, `ETH`, `SOL`, `XRP`, `ADA` or `DOGE`, in uppercase.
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
`Ethereum`, `Solana`, `XRP`, `Cardano` or `Dogecoin`):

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

`GET /api/v1/stream/{symbol}` accepts the same symbols as the price endpoint and returns
`200 OK` with the type `text/event-stream`. The data of a `price` event is the same JSON
object that the price endpoint returns:

```text
event: price
data: {"symbol":"ETH","currency":"USD","price":"1575.80","source":"coinbase","fetched_at":"2026-12-25T15:04:54Z"}

event: unavailable
data: {"detail":"Ethereum price is temporarily unavailable"}
```

An `unavailable` event replaces the price when every source fails. The stream then
continues, and sends prices again once a source recovers. Unsupported symbols return `422`
and exceeded limits return `429`, both before the stream starts.

### 5.2 Price sources

Both endpoints are public and need no API key.

| Source   | Endpoint                                                      | Price field         |
| -------- | ------------------------------------------------------------- | ------------------- |
| Coinbase | `https://api.exchange.coinbase.com/products/{product}/ticker` | `price`             |
| Kraken   | `https://api.kraken.com/0/public/Ticker?pair={pair}`          | `result.{key}.c[0]` |

Kraken's names do not follow one pattern, so they are listed for each coin:

| Coin | Coinbase product | Kraken pair | Kraken result key |
| ---- | ---------------- | ----------- | ----------------- |
| BTC  | `BTC-USD`        | `XBTUSD`    | `XXBTZUSD`        |
| ETH  | `ETH-USD`        | `ETHUSD`    | `XETHZUSD`        |
| SOL  | `SOL-USD`        | `SOLUSD`    | `SOLUSD`          |
| XRP  | `XRP-USD`        | `XRPUSD`    | `XXRPZUSD`        |
| ADA  | `ADA-USD`        | `ADAUSD`    | `ADAUSD`          |
| DOGE | `DOGE-USD`       | `DOGEUSD`   | `XDGUSD`          |

Prices from both sources are rounded to the same number of decimals, so a failover does not
change the format. For the coins added in v5, it is the smallest price step on Coinbase:

| Coin          | Decimals | Example   |
| ------------- | -------- | --------- |
| BTC, ETH, SOL | 2        | `1572.17` |
| XRP           | 4        | `0.8116`  |
| ADA           | 5        | `0.12872` |
| DOGE          | 5        | `0.04966` |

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

| Variable                  | Default | Meaning                                           |
| ------------------------- | ------- | ------------------------------------------------- |
| `CACHE_TTL_SECONDS`       | `2`     | How long a result is reused                       |
| `REQUEST_TIMEOUT_SECONDS` | `3`     | Total limit per upstream call                     |
| `RATE_LIMIT_PER_MINUTE`   | `60`    | Requests per client; `0` disables the limit       |
| `CLIENT_IP_HEADER`        | empty   | Header with the client IP, set by a trusted proxy |
| `STREAM_INTERVAL_SECONDS` | `5`     | Time between stream events, from 1 to 60          |
| `STREAMS_PER_CLIENT`      | `5`     | Open streams per client; `0` disables the limit   |

### 5.5 Request limit

- Requests are counted in memory, in fixed windows of one minute. All counters are
  discarded when a new window starts, so they do not accumulate.
- Only the price endpoints are limited. `/health` must always answer.
- A client is an IPv4 address or an IPv6 `/64` network, because one IPv6 user normally
  controls a whole `/64`.
- The address comes from the connection unless `CLIENT_IP_HEADER` is set. That header is
  only safe if the proxy overwrites whatever value the client sent.
- Do not set it to `X-Forwarded-For` unless the proxy replaces that header. Many proxies
  append to it instead, which keeps the values sent by the client.

### 5.6 Metrics

| Metric                   | Labels                       | Meaning                    |
| ------------------------ | ---------------------------- | -------------------------- |
| `http_requests_total`    | `route`, `status`            | Responses sent             |
| `source_requests_total`  | `source`, `symbol`, `result` | Calls to each price source |
| `source_request_seconds` | `source`                     | Duration of those calls    |

`route` is the route template, never the raw path, so unknown URLs cannot create new
series. The endpoint is public because it only holds totals. Values restart at zero when
the process restarts.

### 5.7 Streams

- Each stream asks the price service for the price, sends an event, waits for the interval
  and repeats. Streams of one coin share its cache, so they cause no extra upstream calls
  while a result is fresh.
- Opening a stream also counts as one price request. The events it sends do not.
- Open streams are counted per client, with the same rules as the request limit. A stream
  stops counting when it ends for any reason, including a client that disconnects.
- Browsers reconnect by themselves after a lost connection, so events carry no IDs: only the
  current price matters, and missed prices are not sent again.
- The `open_streams` metric reports the streams open now, by `symbol`.

### 5.8 Docker image

The project is distributed as source code with a Dockerfile. It has no public deployment.
The image runs one process as an unprivileged user and listens on port 8000 over HTTP.

Uvicorn's access log is turned off in the image, because it records client IP addresses.
The request metrics cover the same need.

Uvicorn waits for open connections when it stops, and a stream never ends by itself. The
image therefore sets a graceful shutdown limit of 5 seconds.

## 6. Design decisions

| Decision                     | Reason                                                                     |
| ---------------------------- | -------------------------------------------------------------------------- |
| FastAPI                      | Async support, validation and OpenAPI documentation with little code       |
| Fetch on demand              | No background worker, and no upstream traffic when nobody is asking        |
| In-memory cache              | Enough for one small service; each process keeps its own copy              |
| Coinbase and Kraken          | Both quote BTC in USD; Binance's main pair is quoted in USDT, a stablecoin |
| Fail instead of stale prices | A wrong price that looks current is worse than a clear error               |
| One price service per coin   | Reuses the v1 cache and failover logic, and keeps coins independent        |
| Fixed list of coins          | Bounds upstream traffic, and each coin needs its own names and decimals    |
| Request limit in memory      | Exact for the single process this service runs; no Redis to operate        |
| Prometheus format            | Widely supported, through one small library                                |
| No public deployment         | Anyone can run the image, with no hosting cost or upkeep                   |
| SSE instead of WebSocket     | Data flows one way; browsers support it and FastAPI includes it            |
| Fixed decimals for each coin | Rounding to the cent would turn a DOGE price of 0.04966 into 0.05          |
| One coin per stream          | Same path and rules as the price endpoint                                  |

## 7. Testing

- **Providers:** valid responses and decimals for every coin, timeouts, error statuses
  and malformed bodies
- **Service:** cache hit, cache expiry, failover, total failure, shared fetches and
  independence between coins
- **API:** response shape for every coin, the BTC default, `200`, `422` and `503` statuses,
  and health check
- **Limiter:** limit reached, new window, separate clients, IPv6 networks, limit disabled
- **Metrics:** totals after successes and failures, and no series for unknown URLs
- **Streams:** first event at once, later events, failure and recovery, `422`, `429`, and
  places freed after a disconnection
- **Docker image:** live prices and streams, `429` despite forged IP address headers, and
  shutdown with an open stream (manual)

Upstream HTTP calls are mocked. A manual smoke test covers the live sources before release.
