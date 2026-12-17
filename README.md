# Water Utility RAG System with MCP Server

## 1. Project Overview

A Retrieval-Augmented Generation (RAG) application that answers questions about water outages, affected areas, and crew information.

The project exposes its Knowledge Assistant through a Model Context Protocol (MCP) server.

The Knowledge MCP server provides two tools:

- `search_knowledge`: Read-only knowledge-base search.
- `create_service_ticket`: Creates a service ticket after explicit user confirmation.

The project also provides a read-only operational data MCP tool that retrieves outage information from Snowflake or Databricks.

The application supports authentication, role-based access control, tenant isolation, area-level authorization, source citations, input validation, and audit logging.

## 2. Technology Stack

- Python 3.15+
- FastAPI
- PostgreSQL 17
- pgvector
- Docker
- Ollama – `nomic-embed-text` (768 dimensions)
- Groq API – `openai/gpt-oss-20b`
- MCP Python SDK
- psycopg
- Snowflake Connector for Python
- Databricks SQL Connector
- httpx
- Argon2 password hashing
- pytest
- Ruff
- Mypy
- Bandit
- pip-audit

## 3. Project Structure

```text
water-utility-rag/
├── backups/
├── data/
├── migrations/
│   └── 003_tenant_area_access.sql
├── scripts/
│   └── test_mcp_client.py
├── src/
│   ├── ask.py
│   ├── auth.py
│   ├── config.py
│   ├── embed_documents.py
│   ├── main.py
│   ├── mcp_server.py
│   ├── retrieval.py
│   └── set_user_password.py
├── tests/
│   ├── test_api.py
│   ├── test_auth.py
│   └── test_mcp_server.py
├── documents.sql
├── schema.sql
├── ticket_schema.sql
├── golden_set.json
├── THREAT_NOTES.md
├── README.md
├── pyproject.toml
└── uv.lock
```

## 4. Dataset

| Dataset | Records |
|---|---:|
| Outage reports | 60 |
| Areas | 80 |
| Crews | 140 |
| **Total** | **280** |

## 5. RAG Architecture

1. Load CSV data into PostgreSQL.
2. Convert records into searchable documents.
3. Store tenant and role permissions.
4. Generate embeddings using Ollama.
5. Store vectors using pgvector.
6. Retrieve relevant documents using semantic similarity.
7. Generate answers using Groq.
8. Return answers with source citations.

## 6. Knowledge MCP Architecture

The Knowledge MCP server runs separately from the FastAPI application.

| Component | Address |
|---|---|
| FastAPI | `http://127.0.0.1:8000` |
| Knowledge MCP server | `http://127.0.0.1:8001/mcp` |
| Health endpoint | `/health` |
| Login endpoint | `/login` |
| Logout endpoint | `/logout` |
| Knowledge API | `/ask` |

### MCP tools

**1. `search_knowledge`**

- Accepts a knowledge question.
- Uses the authenticated user's tenant and role.
- Reuses the existing RAG answer-generation function.
- Returns grounded answers with source citations.
- Does not create or modify records.

**2. `create_service_ticket`**

- Accepts description, category, and location.
- Allows authenticated customers and engineers.
- Validates the input fields.
- Requests explicit confirmation through MCP elicitation.
- Saves the ticket only after confirmation.
- Returns the ticket ID and status.

Allowed categories:

- `no_water`
- `low_pressure`
- `water_leak`
- `water_quality`
- `billing`
- `other`

New tickets receive the default status `open`.

## 7. Authentication and Authorization

The application uses existing database users and authenticated sessions.

- Passwords are hashed using Argon2.
- Login creates a session token.
- MCP requests use the session token as a Bearer token.
- The MCP middleware validates the token.
- Expired, revoked, and invalid sessions are rejected.
- Tenant ID and user identity are derived from the authenticated session.

Ticket creation is restricted to:

| Role | Knowledge search | Ticket creation |
|---|---|---|
| Customer | Yes, subject to document permissions | Yes |
| Engineer | Yes, subject to document permissions | Yes |
| Other roles | Subject to document permissions | No |

## 8. Database

The application uses PostgreSQL and pgvector.

The ticket table is defined separately in `ticket_schema.sql`.

It includes:

- Ticket ID
- Tenant ID
- Creator user ID
- Description
- Category
- Location
- Status
- Creation timestamp

The database enforces category and status constraints and references the existing `users` table.

### Tenant and area access

The migration `migrations/003_tenant_area_access.sql` adds tenant-aware access to operational data.

It:

- Adds `tenant_id` to outage reports, areas, and crews.
- Adds tenant-aware database constraints.
- Creates the `user_area_assignments` table.
- Supports multiple assigned areas per user.
- Adds indexes for tenant and area lookups.

The sandbox assignments are:

| User | Role | Assigned areas |
|---|---|---|
| `u_cust` | Customer | 1–40 |
| `u_eng` | Engineer | 41–80 |
| Admin | Admin | All operational areas within their tenant |

## 9. Operational Data MCP Access

The operational data MCP tool provides controlled, read-only access to outage information from Snowflake and Databricks.

### Service identities

Two separate non-interactive service identities are used.

| Platform | Authentication | Access |
|---|---|---|
| Snowflake | RSA key-pair authentication | Read-only |
| Databricks | OAuth 2.0 machine-to-machine (M2M) | Read-only |

The service identities have only the permissions needed to access the sandbox outage table.

**Snowflake**

- Uses the `WATER_RAG_SVC` service user.
- Uses the `WATER_RAG_READONLY` role.
- Authenticates using an encrypted private key.
- Has `SELECT` access to the sandbox outage table.
- Does not require an interactive user login.

**Databricks**

- Uses the `water-rag-readonly-svc` service principal.
- Uses OAuth client credentials.
- Requests the restricted SQL scope `sql:restricted-query`.
- Has `SELECT` access to the sandbox outage table.
- Does not have workspace admin access.

### Operational data MCP tool

The `query_operational_data` tool retrieves outage information using the authenticated user's identity and permissions.

It supports:

- Outage queries from Snowflake.
- Outage queries from Databricks.
- Crew queries from the application's PostgreSQL database.
- Optional area filtering.
- A maximum query result limit of 50 rows.

The tool returns only the required operational fields rather than entire database records.

### Access rules

| Role | Outage information | Crew information |
|---|---|---|
| Customer | Assigned areas only | Not allowed |
| Engineer | Assigned areas only | Assigned areas only |
| Admin | All areas within own tenant | All areas within own tenant |

All roles are restricted to their own tenant.

Before executing an operational query, the application:

1. Identifies the authenticated user.
2. Retrieves the user's tenant, role, and assigned areas.
3. Checks whether the requested data type is allowed.
4. Checks whether the requested area is assigned to the user.
5. Rejects unauthorized requests before querying the operational data source.

### Query safeguards

- Uses bound parameters instead of SQL string interpolation.
- Enforces a maximum result limit of 50 rows.
- Applies query timeouts.
- Uses tenant and area filters.
- Uses read-only service identities.
- Rejects unauthorized area requests before executing the source query.

### Cache isolation

Operational query results are cached for a short period.

Cache keys include:

- User ID
- Tenant ID
- Role
- Data type
- Data source
- Requested area
- Result limit
- Assigned area IDs

This prevents one user's cached results from being reused by another user with different permissions.

### Audit logging

Operational query activity is logged with metadata such as:

- User ID
- Tenant ID
- Role
- Data type
- Data source
- Requested area
- Result limit
- Query outcome
- Number of returned rows

Logs do not contain passwords, OAuth secrets, private keys, or returned operational records.

## 10. Environment Configuration

Copy the example configuration:

```bash
cp .env.example .env
```

Configure the required environment variables in `.env`.

### Application configuration

```text
DATABASE_URL=YOUR_POSTGRESQL_CONNECTION_STRING
GROQ_API_KEY=YOUR_GROQ_API_KEY
APP_ENV=development
```

### Snowflake configuration

```text
SNOWFLAKE_ACCOUNT=YOUR_ACCOUNT_IDENTIFIER
SNOWFLAKE_USER=WATER_RAG_SVC
SNOWFLAKE_ROLE=WATER_RAG_READONLY
SNOWFLAKE_WAREHOUSE=COMPUTE_WH
SNOWFLAKE_DATABASE=WATER_RAG_SANDBOX
SNOWFLAKE_SCHEMA=OPERATIONAL
SNOWFLAKE_PRIVATE_KEY_FILE=PATH_TO_PRIVATE_KEY
SNOWFLAKE_PRIVATE_KEY_PASSPHRASE=YOUR_LOCAL_PASSPHRASE
```

### Databricks configuration

```text
DATABRICKS_HOST=YOUR_DATABRICKS_HOST
DATABRICKS_CLIENT_ID=YOUR_SERVICE_PRINCIPAL_CLIENT_ID
DATABRICKS_CLIENT_SECRET=YOUR_OAUTH_CLIENT_SECRET
DATABRICKS_HTTP_PATH=YOUR_SQL_WAREHOUSE_HTTP_PATH
```

Keep `.env`, private keys, and service credentials outside version control. Never commit or share secrets.

## 11. Setup

### Install dependencies

```bash
uv sync
```

### Database setup

Start PostgreSQL with pgvector using Docker.

Apply the existing database schema and load the required datasets and documents using the project's SQL scripts.

Apply the tenant and area access migration:

```bash
# Apply migrations/003_tenant_area_access.sql
```

After creating the application users, configure their passwords:

```bash
PYTHONPATH=src uv run python src/set_user_password.py u_cust
```

For an engineer:

```bash
PYTHONPATH=src uv run python src/set_user_password.py u_eng
```

Passwords must contain at least 12 characters.

### Ticket schema

Apply `ticket_schema.sql` to the application database after the existing `users` table has been created.

### Cloud sandbox setup

Configure the Snowflake service user, key pair, read-only role, database, schema, table, and grants.

Configure the Databricks service principal, OAuth secret, SQL warehouse, sandbox table, and read-only grants.

Use the `.env.example` file as a reference for the required configuration variables.

## 12. Running the Application

Start the FastAPI application in Terminal 1:

```bash
PYTHONPATH=src uv run uvicorn main:app --host 127.0.0.1 --port 8000
```

Start the MCP server in Terminal 2:

```bash
PYTHONPATH=src uv run python src/mcp_server.py
```

The MCP endpoint is:

```text
http://127.0.0.1:8001/mcp
```

## 13. Testing the MCP Client

Run the interactive MCP client in Terminal 3:

```bash
PYTHONPATH=src uv run python scripts/test_mcp_client.py
```

The client:

1. Requests user credentials.
2. Authenticates through the FastAPI login endpoint.
3. Connects to the MCP server using the session token.
4. Discovers the available MCP tools.
5. Calls `search_knowledge`.
6. Optionally calls `create_service_ticket`.
7. Requests explicit confirmation before ticket creation.

Type `CREATE` at the confirmation prompt to approve ticket creation. Any other response declines the request.

The interactive client supports MCP form elicitation.

## 14. Testing and Code Quality

Run the complete test suite:

```bash
uv run pytest -v
```

Run Ruff linting:

```bash
uv run ruff check .
```

Check formatting:

```bash
uv run ruff format --check .
```

Run static type checking:

```bash
uv run --frozen --with mypy==2.4.1 mypy src
```

Run security checks:

```bash
uv run --with bandit bandit -r src
uv run --with pip-audit pip-audit
```

### Day 23 validation

The operational data MCP implementation was validated with:

- 34 passing MCP server tests.
- Successful Snowflake key-pair authentication.
- Successful Databricks OAuth M2M authentication.
- Successful parameterized outage queries against both platforms.
- Successful rejection of an unauthorized area request.
- Successful Mypy checks.
- Successful Ruff lint and formatting checks.
- No known vulnerabilities reported by pip-audit.
- No high- or medium-severity Bandit findings.

## 15. Retrieval Evaluation

A golden dataset containing 10 questions was used.

| Metric | Result |
|---|---:|
| Recall@1 | 10/10 (100%) |
| Recall@3 | 10/10 (100%) |
| Recall@5 | 10/10 (100%) |

## 16. Security and Threat Notes

Security considerations and mitigations are documented in `THREAT_NOTES.md`.

Topics include:

- Untrusted MCP tool descriptions.
- Explicit user consent.
- Authentication and authorization.
- Tenant isolation.
- Area-level access control.
- Read-only service identities.
- Bound SQL parameters.
- Query limits and timeouts.
- User-scoped caching.
- Audit logging.
- Sensitive data exposure.
- Production deployment considerations.

## 17. Conclusion

This project demonstrates a RAG-based Water Utility Knowledge Assistant exposed through MCP.

It combines authenticated knowledge search and confirmation-based ticket creation with read-only operational data access through Snowflake and Databricks.

Tenant isolation, role-based permissions, area-level authorization, query safeguards, cache isolation, and audit logging help protect operational data while allowing users to access information relevant to their responsibilities.

## n8n Licence and Usage Notice

This project uses self-hosted n8n for internal use only.

n8n is distributed under the Sustainable Use License, which is not an OSI-approved open-source licence.

License reference: https://docs.n8n.io/n8n-community-license/sustainable-use-license

**Customer deployment restriction:** Before deploying n8n as part of a customer-facing solution, review the complete applicable licence terms and confirm that the intended use is permitted.

No customer deployment should proceed until licensing requirements have been reviewed and confirmed.
