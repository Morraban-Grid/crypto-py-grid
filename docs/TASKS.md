# Tasks

**Status:** all v1 tasks are complete.

Each task is one small commit that leaves the project working. Requirement IDs refer to
the [design document](SDD.md).

| #  | Task                                                                    | Covers              | Done when                                       |
| -- | ----------------------------------------------------------------------- | ------------------- | ----------------------------------------------- |
| 0  | Rename the project and write the specification                          | NFR-5               | The specification is approved                   |
| 1  | Clear out the old learning scripts                                      | NFR-5               | Only crypto-py-grid files remain                |
| 2  | Add `pyproject.toml`, `.gitignore`, the package skeleton and `/health`  | FR-4                | The app starts and `/health` returns `200`      |
| 3  | Add settings, models and the Coinbase and Kraken providers              | NFR-1, NFR-3, NFR-4 | Provider tests pass offline                     |
| 4  | Add the price service with cache, shared fetches and failover           | FR-2, NFR-2         | Service tests pass offline                      |
| 5  | Add `/api/v1/price` and its error response                              | FR-1, FR-3          | API tests pass and a live smoke test succeeds   |
| 6  | Add the Dockerfile and the CI workflow                                  | NFR-4               | The image runs, and CI lints and tests          |
| 7  | Complete the README with setup and usage                                | NFR-5               | A new user can run the API from the README      |

## Commit convention

[Conventional Commits](https://www.conventionalcommits.org), in English:
`feat: add price service with failover`.
