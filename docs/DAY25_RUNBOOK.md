# Day 25 — n8n, FastAPI and MCP Integration Runbook

## 1. Purpose

Connect the n8n orchestrator to the FastAPI Knowledge Assistant API and the authenticated MCP server.

The intended request path is:

n8n Webhook → FastAPI → MCP → RAG retrieval → FastAPI → n8n response.

## 2. Architecture

```mermaid
flowchart TD
    A[User] --> B[n8n Webhook]
    B --> C{Validate message}
    C -->|Invalid| D[HTTP 400 response]
    C -->|Valid| E[WhoAmI - FastAPI]
    E --> F[Ask FastAPI]
    F --> G[Create temporary application session]
    G --> H[MCP Server]
    H --> I[Session authentication middleware]
    I --> J[search_knowledge]
    J --> K[Tenant and role filtered RAG retrieval]
    K --> L[Groq answer generation]
    L --> M[Return answer to FastAPI]
    M --> N[Revoke temporary session]
    N --> O[n8n AI Agent]
    O --> P[Webhook response]
```

## 3. Authentication and Authorization

- n8n webhook uses header authentication to protect incoming requests.
- FastAPI is responsible for validating the user's identity.
- User identity, tenant and role must not be trusted from the webhook payload.
- FastAPI creates a temporary application session.
- FastAPI sends the session token to MCP using a Bearer token.
- MCP middleware validates the session and obtains the authenticated user's details.
- FastAPI revokes the temporary session after the MCP request.

### Local development limitation

The current local integration uses a development-only test identity and service-key fallback.

Microsoft Entra SSO has not yet been verified end to end because an Entra test account is unavailable.

The development fallback must be disabled before production.

## 4. n8n Workflow

Use the existing `water-utility-agent` workflow.

Expected flow:

1. Webhook receives the user question.
2. Valid payload? checks the message.
3. WhoAmI obtains the application memory key from FastAPI.
4. Ask FastAPI sends the question to the API.
5. FastAPI calls the authenticated MCP server.
6. AI Agent receives the API answer.
7. Respond OK returns the answer.

Invalid messages go to Respond 400.

The webhook authentication credential and FastAPI service key are separate credentials. Never include credential values in prompts or logs.

## 5. Starting the Services

From the project root:

```bash
docker compose up -d --build
docker compose ps

## 6. Example Webhook Request

Example request body:

```json
{
  "message": "Which water outages are currently active?"
}

## 7. Verified Tests

The following tests were performed during Day 25 integration.

| Test | Expected Result | Actual Result |
|---|---|---|
| Customer identity lookup | Resolve customer identity | Passed |
| Engineer identity lookup | Resolve engineer identity | Passed |
| Customer MCP knowledge search | Return knowledge answer | Passed |
| Engineer MCP knowledge search | Return knowledge answer | Passed |
| FastAPI to MCP integration | Successfully call MCP | Passed |
| Customer crew-data access | Deny access | Denied correctly |
| Engineer unassigned-area access | Deny access | Denied correctly |
| Invalid data type | Reject invalid input | Rejected correctly |
| Result limit above 50 | Reject limit above 50 | Rejected correctly |
| Revoked MCP session | Reject revoked session | Rejected correctly |
| Customer ticket creation | Save after confirmation | Passed |
| Engineer ticket creation | Save after confirmation | Passed |
| Ticket decline | Do not save ticket | Passed |
| Ticket cancellation | Do not save ticket | Passed |
| Ticket input validation | Reject invalid inputs | Passed |
| Automated test suite | All tests pass | 116 passed |
| Ruff code checks | No linting errors | Passed |

### Test Limitations

- Engineer operational data retrieval for an assigned area is pending Snowflake connection configuration.
- Entra SSO has not been verified end to end.
- The complete n8n AI Agent response flow still requires debugging.

## 8. Outstanding Limitations

The following items still require attention:

1. Microsoft Entra SSO has not been verified end to end because an Entra test account is unavailable.
2. The local development authentication fallback must be disabled before production.
3. The n8n AI Agent response did not match the successful direct FastAPI response during the earlier webhook test.
4. Snowflake operational data retrieval is pending because local connection settings are incomplete.
5. Databricks operational data retrieval has not been verified end to end.
6. The complete n8n workflow has not been independently verified for both customer and engineer identities.

## 9. Security Checklist

Before production deployment, complete the following checks:

- [ ] Disable development authentication and the development test identity.
- [ ] Verify Microsoft Entra token validation end to end.
- [ ] Rotate the webhook authentication credential if it was exposed.
- [ ] Keep API keys and private keys outside source control.
- [ ] Never trust caller-supplied user IDs, tenant IDs or roles.
- [ ] Do not expose session tokens or personal data in prompts and logs.
- [ ] Verify tenant-level and area-level access restrictions.
- [ ] Use read-only service identities for operational queries.
- [ ] Apply query limits and timeouts.
- [ ] Require explicit user confirmation before creating service tickets.
- [ ] Review authentication, authorization and audit logging before production.

## 10. Legacy Workflow Export

The saved `n8n/workflows/water-utility-agent.json` is an older workflow definition.

It uses caller-supplied user identity and an AI-selected HTTP tool. It does not represent the current live Day 25 workflow.

Do not import this legacy JSON as the current workflow.

Export the verified live workflow from n8n and update the saved JSON only after reviewing its nodes, connections and credentials.

Never include credential values, API keys or session tokens in the exported workflow or documentation.
