# opsline

A small toolkit for running a service in a customer's cloud. It uses only the
Python standard library. Tests use pytest.

## What is in the package

| File | What it does |
|------|--------------|
| `opsline/settings.py` | Reads settings from environment variables, with defaults. |
| `opsline/logger.py` | Writes one JSON line per event. |
| `opsline/transport.py` | A fake network layer for tests. It plays back a script of replies and errors. |
| `opsline/retry.py` | Calls a function again after a failure, waiting longer each time. |
| `opsline/client.py` | A small HTTP-like client. It sends requests through a transport and retries server errors. |
| `opsline/costs.py` | Counts tokens, turns them into money and stops a user who goes over budget. |
| `opsline/health.py` | Runs health probes and builds one report. |
| `opsline/rollout.py` | Switches the live version and rolls back if the new version is not healthy. |

## Settings

| Variable | Default | Meaning |
|----------|---------|---------|
| `OPSLINE_SERVICE_NAME` | `opsline` | Name written in every log line. |
| `OPSLINE_MAX_RETRIES` | `3` | How many times a failed call is tried again. |
| `OPSLINE_BACKOFF_BASE_S` | `0.5` | Seconds to wait before the first retry. The wait doubles each time. |
| `OPSLINE_BACKOFF_CAP_S` | `8.0` | The longest single wait, in seconds. |
| `OPSLINE_REQUEST_TIMEOUT_S` | `2.0` | Seconds before one request gives up. |
| `OPSLINE_USER_BUDGET_USD` | `5.0` | Money each user may spend. |
| `OPSLINE_PRICE_PER_1K_TOKENS_USD` | `0.002` | Price of 1,000 tokens. |
| `OPSLINE_ACTIVE_VERSION` | `v1` | The version that is live at start. |
| `OPSLINE_LOG_LEVEL` | `INFO` | `DEBUG`, `INFO`, `WARNING` or `ERROR`. |

## Run the tests

```
python -m pytest -q
```
