#!/usr/bin/env bash
set -euo pipefail

DB=water_rag_test_db

# Recreate the disposable CI test database.
psql -v ON_ERROR_STOP=1 -d postgres \
  -c "DROP DATABASE IF EXISTS ${DB}" \
  -c "CREATE DATABASE ${DB}"

# Load the application schema and required extensions.
psql -v ON_ERROR_STOP=1 -d "${DB}" \
  -c "CREATE EXTENSION IF NOT EXISTS vector" \
  -f schema.sql \
  -f documents.sql \
  -f migrations/001_authentication.sql \
  -f ticket_schema.sql \
  -f migrations/006_guardrail_audit.sql

echo "Test database ${DB} is ready."
