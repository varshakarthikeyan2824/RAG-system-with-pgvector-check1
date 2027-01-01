# opsline runbook

opsline is a Python library, not a server. It runs inside the application that imports it.
`<...>` marks something you must fill in.

## Incident handover

| Order | Who | When | Contact |
|---|---|---|---|
| 1 | On-call engineer: `<name>` | Any alert | `<phone / pager>` |
| 2 | Service owner: `<name>` | No acknowledgement in 15 min, or rollback did not help | `<phone>` |
| 3 | Customer's cloud contact: `<name>` | Fault is in their network, access or cloud resources | `<phone>` |

(15 minutes is a proposed value.)

Check first, in this order:
1. `rollout_rolled_back`: read `failed`, `restored`, `reason`.
2. `request_failed`, then `retry_scheduled`: which path, which error.
3. `health_checked` with `"healthy": false`: which dependency. This line is level INFO.
4. `budget_exceeded`: which user. This is a limit, not an outage.
5. Whether anything was deployed or a setting changed just before.

Hand over in writing: start time, live version, what you saw, what you did, what is still open.

## Start
1. Set the `OPSLINE_*` variables (table in README.md). Set `OPSLINE_ACTIVE_VERSION` explicitly.
2. Run `python -m pytest -q`. Every test must pass.
3. Start the host application: `<command>`.

## Stop
`<command to stop the host application>`. Budget totals and rollout history are held in memory
and are lost. Every user starts again at $0 spent.

## Deploy
1. Take a backup (below) and note the live version.
2. Install the new code and run the tests.
3. The host calls `Rollout.switch_to("<version>")`. `True` means it stayed live.
4. After success, set `OPSLINE_ACTIVE_VERSION` to the new version, or a restart reverts it.

The new version is live *while* it is being checked. Probes need their own timeout.

## Rollback
- Automatic: a failed or crashing health check restores the previous version.
- Manual, in the running process: `rollout.rollback("<reason>")`. It goes back one step, once.
- After a restart: set `OPSLINE_ACTIVE_VERSION=<last good version>` and restart.
- Rehearse: `python -m scripts.rollback_drill`

## Backup and restore
Back up the code (from `opsline_lab/`): `tar czf opsline-backup.tar.gz opsline tests scripts pytest.ini README.md RUNBOOK.md`

Store the `OPSLINE_*` values and the host application's version with it.

Restore, in an empty directory:

    tar xzf opsline-backup.tar.gz
    python -m venv .venv && . .venv/bin/activate
    pip install pytest
    python -m pytest -q
    python -m scripts.rollback_drill

## Logs, alerts, budget
Logs are JSON lines on stderr. opsline sends no alerts itself. In the log system, alert on:

| Condition | Action |
|---|---|
| `level` = `ERROR` | Page on-call for `request_failed` and `rollout_rolled_back`; ticket for `budget_exceeded` |
| `event` = `health_checked` and `healthy` = false | Page on-call |

The host must pass `log=` to `CostTracker`, or `budget_exceeded` is never written.

Budget: $5.00 per user, $0.002 per 1,000 tokens (defaults). The call that crosses the limit is
counted, then `BudgetExceeded` is raised, so the host must stop further work itself.

## Known risks
- `post` is retried like `get`. A timed-out POST may run twice.
- With defaults, one request can take about 11.5 s (4 tries of 2 s plus 3.5 s of waits),
  if the transport honors the timeout.
- The only transport in this package is a fake one. The host supplies the real one.
- A misspelled `OPSLINE_LOG_LEVEL` raises `KeyError` when the logger is created.
