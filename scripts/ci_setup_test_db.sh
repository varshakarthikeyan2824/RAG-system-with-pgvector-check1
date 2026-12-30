#!/usr/bin/env bash
set -euo pipefail

DB=water_rag_test_db
CONTAINER=water-rag-db-1

# Recreate the disposable CI test database.
docker exec "${CONTAINER}" psql -U water_user -d postgres \
  -c "DROP DATABASE IF EXISTS ${DB}" \
  -c "CREATE DATABASE ${DB}"

# Load the application schema and required extensions.
docker exec -i "${CONTAINER}" psql -v ON_ERROR_STOP=1 \
  -U water_user -d "${DB}" \
  -c "CREATE EXTENSION IF NOT EXISTS vector" < /dev/null

docker exec -i "${CONTAINER}" psql -v ON_ERROR_STOP=1 \
  -U water_user -d "${DB}" \
  < schema.sql

docker exec -i "${CONTAINER}" psql -v ON_ERROR_STOP=1 \
  -U water_user -d "${DB}" \
  < documents.sql

docker exec -i "${CONTAINER}" psql -v ON_ERROR_STOP=1 \
  -U water_user -d "${DB}" \
  < migrations/001_authentication.sql

docker exec -i "${CONTAINER}" psql -v ON_ERROR_STOP=1 \
  -U water_user -d "${DB}" \
  < ticket_schema.sql

docker exec -i "${CONTAINER}" psql -v ON_ERROR_STOP=1 \
  -U water_user -d "${DB}" \
  < migrations/006_guardrail_audit.sql

docker exec -i "${CONTAINER}" psql -v ON_ERROR_STOP=1 \
  -U water_user -d "${DB}" \
  < migrations/007_llm_cost_tracking.sql

echo "Test database ${DB} is ready."
