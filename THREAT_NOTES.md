
# MCP Server – Security Threat Notes

## 1. Overview

The Water Utility MCP server exposes two tools:

- `search_knowledge`: Read-only search of water utility knowledge documents.
- `create_service_ticket`: Creates a service ticket after explicit user confirmation.

The server uses existing application sessions for authentication and applies role-based and tenant-based access controls.

## 2. Threats and Mitigations

### Threat 1: Untrusted Tool Descriptions

**Risk:**
MCP tool descriptions and metadata may contain misleading or malicious instructions. An AI agent might treat these descriptions as trusted instructions.

**Mitigation:**
- Treat tool descriptions and returned content as untrusted input.
- Do not allow tool descriptions to override system or application security policies.
- Validate permissions and inputs on the server.
- Review tools before connecting them to an AI agent.

### Threat 2: Unauthorized Ticket Creation

**Risk:**
An AI agent could create tickets without the user's knowledge or approval.

**Mitigation:**
- Require explicit user confirmation through MCP elicitation.
- Create a ticket only when the client accepts and confirms with `confirmed=true`.
- Treat declined, cancelled, and unconfirmed requests as unsuccessful.
- Do not rely only on the AI agent's statement that the user approved.

### Threat 3: Unauthorized Access

**Risk:**
An unauthenticated or unauthorized caller could access knowledge documents or create tickets.

**Mitigation:**
- Authenticate requests using existing application session tokens.
- Reject missing, invalid, expired, or revoked sessions.
- Allow ticket creation only for customer and engineer roles.
- Derive the user's identity from the authenticated session.

### Threat 4: Cross-Tenant Data Exposure

**Risk:**
A user could access another tenant's knowledge documents or create tickets under another tenant.

**Mitigation:**
- Derive tenant ID from the authenticated user.
- Apply tenant and role filters during document retrieval.
- Never accept tenant ID or creator identity directly from tool arguments.
- Store tickets with the authenticated user's tenant ID.

### Threat 5: Invalid or Malicious Inputs

**Risk:**
Unexpected input could cause invalid records, database errors, or misuse of the ticket tool.

**Mitigation:**
- Reject empty descriptions and locations.
- Limit description to 500 characters.
- Limit location to 200 characters.
- Validate ticket categories against an allowlist.
- Use parameterized SQL queries.

### Threat 6: Sensitive Data Exposure

**Risk:**
Authentication tokens, passwords, or sensitive tenant information could be exposed through logs or tool responses.

**Mitigation:**
- Never return passwords or session tokens through MCP tools.
- Avoid logging credentials and authorization headers.
- Return only the information needed by the client.
- Keep secrets in environment variables rather than source code.

## 3. Safe MCP Usage

- Connect only to reviewed MCP servers.
- Treat tool outputs as untrusted data.
- Request user approval before consequential actions.
- Use least-privilege database credentials.
- Test with synthetic data in development and test environments.
- Do not connect this prototype to production systems without security review.

## 4. Testing Performed

The following scenarios were tested:

| Scenario | Result |
|---|---|
| Missing authentication | Rejected |
| Invalid authentication | Rejected |
| Authenticated knowledge search | Passed |
| Empty and oversized questions | Rejected |
| Customer ticket creation | Passed |
| Engineer ticket creation | Passed |
| Unauthorized role ticket creation | Rejected |
| Invalid ticket inputs | Rejected |
| Declined confirmation | No ticket saved |
| Cancelled confirmation | No ticket saved |
| False confirmation | No ticket saved |
| Database ticket verification | Passed |

Automated test result: 35 passed.

## 5. Remaining Security Considerations

This is a development prototype. Before production deployment:

- Use a dedicated least-privilege database account.
- Enforce HTTPS for remote MCP connections.
- Review session expiry and revocation policies.
- Add appropriate monitoring and audit logging.
- Conduct security testing of the MCP client and server.
- Review the elicitation experience for every supported client.
