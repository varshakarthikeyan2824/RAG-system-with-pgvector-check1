#!/usr/bin/env bash
set -euo pipefail

DB=water_rag_test_db

# Recreate the disposable CI test database.
psql -v ON_ERROR_STOP=1 -d postgres \
  -c "DROP DATABASE IF EXISTS ${DB}" \
  -c "CREATE DATABASE ${DB}"

# Enable pgvector.
psql -v ON_ERROR_STOP=1 -d "${DB}" \
  -c "CREATE EXTENSION IF NOT EXISTS vector"

# Load the application schema and required migrations.
for schema_file in \
  schema.sql \
  documents.sql \
  migrations/001_authentication.sql \
  ticket_schema.sql \
  migrations/006_guardrail_audit.sql \
  migrations/007_llm_cost_tracking.sql
do
  psql -v ON_ERROR_STOP=1 -d "${DB}" -f "${schema_file}"
done

echo "Test database ${DB} is ready."
