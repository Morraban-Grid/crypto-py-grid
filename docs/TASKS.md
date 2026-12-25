# Tasks

**Status:** all v1 to v4 tasks are complete. The v5 specification is approved.

Each task is one small commit that leaves the project working. Requirement IDs refer to
the [design document](SDD.md).

## v1: Bitcoin

| # | Task                                                                   | Covers              | Done when                                     |
| - | ---------------------------------------------------------------------- | ------------------- | --------------------------------------------- |
| 0 | Rename the project and write the specification                         | NFR-5               | The specification is approved                 |
| 1 | Clear out the old learning scripts                                     | NFR-5               | Only crypto-py-grid files remain              |
| 2 | Add `pyproject.toml`, `.gitignore`, the package skeleton and `/health` | FR-4                | The app starts and `/health` returns `200`    |
| 3 | Add settings, models and the Coinbase and Kraken providers             | NFR-1, NFR-3, NFR-4 | Provider tests pass offline                   |
| 4 | Add the price service with cache, shared fetches and failover          | FR-2, NFR-2         | Service tests pass offline                    |
| 5 | Add `/api/v1/price` and its error response                             | FR-1, FR-3          | API tests pass and a live smoke test succeeds |
| 6 | Add the Dockerfile and the CI workflow                                 | NFR-4               | The image runs, and CI lints and tests        |
| 7 | Complete the README with setup and usage                               | NFR-5               | A new user can run the API from the README    |

## v2: Ethereum and Solana

| #  | Task                                                             | Covers            | Done when                                                   |
| -- | ---------------------------------------------------------------- | ----------------- | ----------------------------------------------------------- |
| 8  | Specify ETH and SOL support                                      | NFR-5             | The specification is approved                               |
| 9  | Add the Coinbase and Kraken providers for ETH and SOL            | FR-2, NFR-1       | Provider tests pass offline for the three coins             |
| 10 | Make the price service and the response model work for any coin  | NFR-2, NFR-6      | Service tests pass offline, including coin independence     |
| 11 | Add `/api/v1/price/{symbol}` and keep `/api/v1/price` as BTC     | FR-3, FR-5 – FR-7 | API tests pass and a live smoke test succeeds for each coin |
| 12 | Update the README and descriptions, and set the version to 0.2.0 | NFR-5             | The README documents the three coins                        |

## v3: Limits and metrics

This version first included a deployment on Render. It was dropped in task 17.

| #  | Task                                                   | Covers       | Done when                                                              |
| -- | ------------------------------------------------------ | ------------ | ---------------------------------------------------------------------- |
| 13 | Specify the request limit, metrics and deployment      | NFR-5        | The specification is approved                                          |
| 14 | Add the request limit for each client                  | FR-8, NFR-7  | Limiter and API tests pass offline                                     |
| 15 | Add `/metrics`                                         | FR-9, NFR-8  | Metrics tests pass offline                                             |
| 16 | Add `render.yaml` and turn off the access log          | NFR-8        | The image runs locally with its settings                               |
| 17 | Remove Render and the public deployment from the scope | NFR-5        | No file depends on a hosting platform                                  |
| 18 | Set the version to 1.0.0 and test the final image      | NFR-5, NFR-7 | The image serves live prices and forged headers do not avoid the limit |

## v4: Streaming

| #  | Task                                                           | Covers                       | Done when                                                      |
| -- | -------------------------------------------------------------- | ---------------------------- | -------------------------------------------------------------- |
| 19 | Specify price streaming                                        | NFR-5                        | The specification is approved                                  |
| 20 | Add the limit on open streams                                  | FR-12                        | Limiter tests pass offline                                     |
| 21 | Add `/api/v1/stream/{symbol}` and the `open_streams` metric    | FR-10 – FR-12, NFR-9, NFR-10 | Stream tests pass offline, including disconnection             |
| 22 | Limit the shutdown time in the image                           | NFR-10                       | A container with an open stream stops within about 5 seconds   |
| 23 | Update the README, set the version to 1.1.0 and test the image | NFR-5                        | The README documents streams and the image streams live prices |

## v5: XRP, ADA and DOGE

| #  | Task                                                           | Covers            | Done when                                                              |
| -- | -------------------------------------------------------------- | ----------------- | ---------------------------------------------------------------------- |
| 24 | Specify XRP, ADA and DOGE support                              | NFR-5             | The specification is approved                                          |
| 25 | Round prices to each coin's decimals                           | NFR-1             | Provider tests pass offline, and BTC, ETH and SOL prices do not change |
| 26 | Add XRP, ADA and DOGE to the providers, prices and streams     | FR-2, FR-5, FR-10 | Tests pass offline for the six coins                                   |
| 27 | Update the README, set the version to 1.2.0 and test the image | NFR-5             | The image serves and streams live prices for the six coins             |

## Commit convention

[Conventional Commits](https://www.conventionalcommits.org), in English:
`feat: add price service with failover`.
