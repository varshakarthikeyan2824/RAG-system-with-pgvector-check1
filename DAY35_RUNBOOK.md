# Day 35 Operations Runbook

Project: Water Utility Knowledge Assistant
Environment: Local Docker Compose and Kind Kubernetes
Kubernetes context: kind-water-rag
Namespace: default

## 1. Application health

Application health endpoint:
https://localhost/health

Expected response:
{"status":"healthy"}

Database:
- Name: water_rag_db
- User: water_user
- Port: 5432

Current environment status (31 Dec 2026):
- Docker Compose app and MCP image: water-rag:release-b
- Kind Kubernetes deployment image: water-rag:release-c
- Kubernetes context: kind-water-rag
- Deployment: water-rag, 1/1 available

Compose and Kind are separate environments. Check the live rollout
history before selecting a Kubernetes rollback revision. Revision
numbers change after deployment and rollback operations.

## 2. Start the application

### Docker Compose

Start all services:

    docker compose up -d

Check service status:

    docker compose ps

Check application health:

    curl -k https://localhost/health

### Kubernetes

Check cluster:

    kubectl config current-context
    kubectl get nodes

Start the application:

    kubectl scale deployment/water-rag --replicas=1

Verify:

    kubectl rollout status deployment/water-rag
    kubectl get pods

### Smoke test (required)

`/health` only shows that the process answers. Also check:

    curl -k https://localhost/health/ready

Then sign in at https://localhost/knowledge and ask one question of more than
10 words, which uses the Groq route, and one short question, which uses Ollama.
Ollama must be running on the host.

### First start on an empty volume

The database scripts in docker-compose.yml run only when `pg_data` is empty.
An existing volume needs any new migration applied by hand.

## 3. Stop the application

### Docker Compose

Stop services gracefully:

    docker compose stop

Start them again without deleting persistent data:

    docker compose up -d

IMPORTANT:
docker compose down removes containers and networks.
Never use docker compose down -v for routine shutdown.
The -v option deletes persistent volumes.

### Kubernetes

Stop application replicas:

    kubectl scale deployment/water-rag --replicas=0

Verify:

    kubectl get pods

Restore service:

    kubectl scale deployment/water-rag --replicas=1
    kubectl rollout status deployment/water-rag

## 4. Deploy a new Kubernetes version

1. Confirm the new image exists.
2. Load the image into Kind:

    kind load docker-image water-rag:<release-tag> --name water-rag

3. Update the deployment:

    kubectl set image deployment/water-rag \
      water-rag=water-rag:<release-tag>

4. Monitor deployment:

    kubectl rollout status deployment/water-rag

5. Verify image and health:

    kubectl get deployment water-rag -o wide
    kubectl get pods
    kubectl logs deployment/water-rag

Do not declare deployment successful until the new pod is Ready
and the application health check succeeds.

## 5. Rollback procedure

If the new deployment fails:

1. Check deployment status and logs.
2. Identify the last known working revision.
3. Roll back:

    kubectl rollout undo deployment/water-rag

For a specific rollback, first inspect available revisions:

    kubectl rollout history deployment/water-rag

Inspect the selected revision before rolling back:

    kubectl rollout history deployment/water-rag --revision=<revision>

Then use the confirmed known-good revision:

    kubectl rollout undo deployment/water-rag --to-revision=<revision>

4. Verify:

    kubectl rollout status deployment/water-rag
    kubectl rollout history deployment/water-rag
    kubectl get deployment water-rag -o wide
    kubectl get pods

5. Confirm application health before declaring recovery.

Always confirm the target image from rollout history before rollback.
Do not rely on fixed revision numbers from an earlier rehearsal.

### Docker Compose rollback

Always build a new tag for a new release. Running `docker compose build` with an
old tag overwrites the image you would roll back to. To roll back, set the `app`
and `mcp` image tags in docker-compose.yml to the previous release, then:

    docker compose up -d --no-build app mcp

Database migrations are not undone by an image rollback.

## 6. Database backup and restore

### Create backup

Create the backup directory if necessary:

    mkdir -p backups

Create a PostgreSQL custom-format backup:

    docker compose exec -T db sh -c \
      'pg_dump -Fc -U "$POSTGRES_USER" "$POSTGRES_DB"' \
      > backups/day35_water_rag.dump

Check the backup:

    test -s backups/day35_water_rag.dump
    pg_restore --list < backups/day35_water_rag.dump
    sha256sum backups/day35_water_rag.dump

### Restore into a clean environment

The Day 35 restore test used a separate PostgreSQL 17 container and
a dedicated volume. It did not overwrite the application database.

Create the temporary restore environment:

    docker run -d --name day35-restore-db \
      --env-file postgres.env \
      -v day35_restore_pg_data:/var/lib/postgresql/data \
      pgvector/pgvector:pg17

Wait for PostgreSQL readiness:

    docker exec day35-restore-db sh -c \
      'pg_isready -U "$POSTGRES_USER" -d "$POSTGRES_DB"'

Restore the custom-format backup:

    docker exec -i day35-restore-db sh -c \
      'pg_restore --exit-on-error --no-owner --no-privileges \
      -U "$POSTGRES_USER" -d "$POSTGRES_DB"' \
      < backups/day35_water_rag.dump

Verify tables and compare row counts with the source database.
Also verify the vector extension:

    docker exec day35-restore-db sh -c \
      'psql -U "$POSTGRES_USER" -d "$POSTGRES_DB" -c \
      "SELECT extname, extversion FROM pg_extension WHERE extname = ''vector'';"'

After verification, remove only the temporary test resources:

    docker rm -f day35-restore-db
    docker volume rm day35_restore_pg_data

Never remove the original application database volume.

## 7. Logging, tracing and budget

### Logging

Docker logging configuration:
- Driver: json-file
- Maximum log size: 10 MB
- Maximum files: 3

Inspect logs:

    docker compose logs --tail=100 app
    docker compose logs --tail=100 db

### Tracing

OpenTelemetry exports traces to Jaeger.

Endpoint:

    http://jaeger:4317

Jaeger UI:

    http://localhost:16686

Check Jaeger availability and confirm traces are received.

### LLM cost controls

Current settings:
- Daily LLM budget: USD 0.50
- Maximum input tokens: 8000
- Maximum output tokens: 512
- LLM kill switch: False

Budget enforcement is implemented in the LLM gateway.

### Kill switch

Set `LLM_KILL_SWITCH=true` in app.env, then recreate the containers (a plain
restart does not reload app.env, and settings are cached in the process):

    docker compose up -d --force-recreate app mcp

This applies to Compose only. The budget does not turn the kill switch on: it
refuses requests for that user until the next UTC day. On `/ask`, a budget or
kill-switch refusal currently appears as HTTP 502.

### Alerts

No alerting is deployed. Proposed rules, using the Day 33 thresholds:

| Alert | Condition | First check |
|---|---|---|
| Latency | p95 `POST /ask` above 10 s for 5 min | Jaeger: which span is slow |
| Error rate | 5xx above 5% for 5 min | `docker compose logs app mcp`; budget and kill switch |
| Groundedness | Failures above 10% for 10 min | `rag.groundedness` spans; recent document changes |

Alerting requires a confirmed notification destination and responsible owner.
Do not treat Jaeger tracing as an alerting system.

## 8. Incident handover and escalation

Follow this escalation order:

1. Application operator / first responder
   - Check application health.
   - Check container and pod status.
   - Inspect recent application logs.
   - Record the error and impact.

2. Application owner / FDE
   - Check recent code and deployment changes.
   - Check readiness and liveness probes.
   - Check LLM budget and kill-switch status.
   - Decide whether rollback is required.

3. Platform / infrastructure and database owner
   - Check Kubernetes cluster and Docker health.
   - Check PostgreSQL availability and storage.
   - Verify backup and restore readiness.
   - Assist with infrastructure recovery.

4. Security owner (if a security incident is suspected)
   - Investigate suspicious access and audit events.
   - Preserve relevant evidence.
   - Follow the security incident process.

### Handover information

Share:
- Incident date and time.
- Affected service.
- User impact.
- Error messages and relevant logs.
- Recent deployment or configuration changes.
- Checks already performed.
- Current recovery status.
- Next action and responsible person.

Use the organization's approved on-call contacts and escalation channels.
Do not share passwords, API keys, tokens or sensitive user data.

## 9. Final operational checks

Before declaring the application ready:

- [ ] Application starts successfully.
- [ ] Application stops gracefully.
- [ ] Database is healthy.
- [ ] Deployment completes successfully.
- [ ] Rollback is verified.
- [ ] Backup is created.
- [ ] Restore into a clean environment is verified.
- [ ] Logs are available and rotated.
- [ ] OpenTelemetry traces are received.
- [ ] LLM budget and kill switch are checked.
- [ ] Alerting gap and responsible owner are documented.
- [ ] Incident handover instructions are available.
- [ ] No secrets are committed or exposed.

## 10. Operational limitations and open items

- Kubernetes application currently has no dedicated water-rag Service.
- No dedicated alerting configuration was found in the inspected files.
- The Kind cluster is a local learning environment, not a production cluster.
- The LangGraph agent stores paused approvals in memory; a restart loses them.
- Production on-call names and contact details must be supplied by the project owner.

Record actual backup, restore and rollback rehearsal evidence
before marking this runbook complete.


## 11. Day 35 rehearsal evidence

Date: 31 December 2026

### Backup and restore

- Backup: `backups/day35_water_rag.dump`
- Format: PostgreSQL custom archive
- Size: approximately 1.1 MB
- SHA-256: `c2e954c35d662aa78cb4cf7d72dee44062e0e02d7cb8773f7d0a4d0ee2ff6fd6`
- Archive listing succeeded; 90 TOC entries.
- Restored into a separate PostgreSQL 17 container and volume.
- All 14 source and restored table row counts matched.
- `vector` extension verified at version 0.8.7.
- Temporary restore container and volume were removed after verification.

### Kubernetes rollback rehearsal

- Starting image: `water-rag:release-c`
- Rolled back to: `water-rag:release-b` (revision 3 at inspection time).
- Rollout completed successfully; replacement pod was Ready.
- Restored: `water-rag:release-c` (revision 4 at inspection time).
- Final rollout completed successfully; pod was Ready.
- In-pod `/health` returned `{"status":"healthy"}`.
- Kubernetes warned that rollback does not update the
  `kubectl.kubernetes.io/last-applied-configuration` annotation.
  Review configuration management before a future `kubectl apply`.

### Final service verification

- Docker Compose services were running.
- App, database, MCP, LangGraph and Presidio reported healthy.
- HTTPS `/health` returned HTTP 200 and `{"status":"healthy"}`.
- PostgreSQL readiness check succeeded.
- Compose app/MCP remained on release-b; Kind deployment ended on release-c.

### Observability and cost settings inspected

- Docker logging: json-file, 10 MB maximum file size, 3 files.
- OpenTelemetry exporter endpoint configured to Jaeger at `http://jaeger:4317`.
- Jaeger UI mapped to `http://localhost:16686`.
- Trace receipt was not independently verified during this rehearsal.
- Daily LLM budget: USD 0.50.
- Maximum input tokens: 8000.
- Maximum output tokens: 512.
- LLM kill switch: disabled (`False`) at inspection time.
- No dedicated alerting integration was found in the inspected configuration.

### Remaining operational follow-ups

- Supply actual on-call names and contact channels.
- Decide and configure an alerting destination and alert ownership.
- Verify trace receipt and alert delivery in a future observability test.
- Review the Kubernetes apply/rollback configuration-management warning.

## Day 35 status (31 December 2026)

Closed with open items:
- Alerts: rules proposed, none deployed.
- Smoke test with a real question after the latest fixes: not yet run.

### Update (1 January 2027)

Smoke test partly passed: sign-in works and the Groq route gives a cited answer.

Open items:
- The Ollama route (qwen3:1.7b) answers "I don't know" to "Is Elm 002 currently
  active?". Before the prompt change, its reply was correct but had no citation.
- The PII filter mistakes the outage name "Kestrel" for a person.
- No alerts deployed.
