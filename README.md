# Water Utility RAG System with MCP Server

## 1. Project Overview

A Retrieval-Augmented Generation (RAG) application that answers questions about water outages, affected areas, and crew activities.

The project also exposes its Knowledge Assistant through a Model Context Protocol (MCP) server.

The MCP server provides two tools:

- `search_knowledge`: Read-only knowledge-base search.
- `create_service_ticket`: Creates a service ticket after explicit user confirmation.

The application supports authentication, role-based access control, tenant isolation, source citations, and input validation.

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
- Argon2 password hashing
- pytest and Ruff

## 3. Project Structure

```text
water-utility-rag/
├── data/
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
| Total | 280 |

## 5. RAG Architecture

1. Load CSV data into PostgreSQL.
2. Convert records into searchable documents.
3. Store tenant and role permissions.
4. Generate embeddings using Ollama.
5. Store vectors using pgvector.
6. Retrieve relevant documents using semantic similarity.
7. Generate answers using Groq.
8. Return answers with source citations.

## 6. MCP Architecture

The MCP server runs separately from the FastAPI application.

| Component | Address |
|---|---|
| FastAPI | `http://127.0.0.1:8000` |
| MCP server | `http://127.0.0.1:8001/mcp` |
| Health endpoint | `/health` |
| Login endpoint | `/login` |
| Logout endpoint | `/logout` |
| Knowledge API | `/ask` |

### MCP tools

**1. search_knowledge**

- Accepts a knowledge question.
- Uses the authenticated user's tenant and role.
- Reuses the existing RAG answer-generation function.
- Returns grounded answers with source citations.
- Does not create or modify records.

**2. create_service_ticket**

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
| Customer | Yes | Yes |
| Engineer | Yes | Yes |
| Other roles | Yes, subject to document permissions | No |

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

## 9. Setup

### Install dependencies

```bash
uv sync
```

### Configure environment variables

Copy the example configuration:

```bash
cp .env.example .env
```

Update `.env` with the correct PostgreSQL connection string and Groq API key.

Example:

```text
DATABASE_URL=postgresql://username:password@localhost:5434/water_rag_db
GROQ_API_KEY=YOUR_GROQ_API_KEY
APP_ENV=development
```

Do not commit `.env` or share credentials.

### Database setup

Start PostgreSQL with pgvector using Docker.

Apply the existing database schema and load the required datasets and documents using the project's SQL scripts.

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

## 10. Running the Application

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

## 11. Testing the MCP Client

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

## 12. Testing and Code Quality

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

The current automated test suite contains 35 passing tests.

## 13. Retrieval Evaluation

A golden dataset containing 10 questions was used.

| Metric | Result |
|---|---:|
| Recall@1 | 10/10 (100%) |
| Recall@3 | 10/10 (100%) |
| Recall@5 | 10/10 (100%) |

## 14. Security and Threat Notes

Security considerations and mitigations are documented in `THREAT_NOTES.md`.

Topics include:

- Untrusted MCP tool descriptions.
- Explicit user consent.
- Authentication and authorization.
- Tenant isolation.
- Input validation.
- Sensitive data exposure.
- Production deployment considerations.

## 15. Conclusion

This project demonstrates a RAG-based Knowledge Assistant exposed through MCP, with authenticated tool access and explicit user confirmation for service-ticket creation.

## n8n Licence and Usage Notice

This project uses self-hosted n8n for internal use only.

n8n is distributed under the Sustainable Use License, which is not an OSI-approved open-source licence.

License reference: https://docs.n8n.io/n8n-community-license/sustainable-use-license

**Customer deployment restriction:** Before deploying n8n as part of a customer-facing solution, review the complete applicable license. If permitted use is unclear, contact license@n8n.io or consult the company's legal team.

No customer deployment should proceed until licensing requirements have been reviewed and confirmed.
