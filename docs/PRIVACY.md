# Privacy and Data Retention Note

## 1. Purpose

This document describes how the Water Utility Knowledge Assistant processes personal information, which services receive data, and what retention controls are currently implemented.

Testing must use synthetic personal information only.

## 2. Data Processing and Providers

| Service | Data processed | Purpose |
|---|---|---|
| Application | User questions and retrieved documents | Answer generation and retrieval |
| Presidio Analyzer | Original text before redaction | Detect personal information |
| Ollama (`nomic-embed-text`) | Document content and redacted search questions | Generate embeddings |
| Groq (`openai/gpt-oss-20b`) | Redacted questions and retrieved document context | Generate answers |
| PostgreSQL | User records, documents, embeddings, sessions, authentication flows, and operational data | Application storage |
| Microsoft Entra ID | Authentication and identity information | User sign-in |
| Snowflake | Authorized outage and crew query data | Operational data access |
| Databricks | Authorized outage query data | Operational data access |

Presidio runs as a Docker service in the configured deployment. Ollama runs on the host machine. Groq is an external model provider.

Snowflake and Databricks are optional operational data sources.

## 3. PII Protection

- Regular expressions detect email addresses and phone numbers.
- Presidio Analyzer detects additional personal information.
- User questions are redacted before retrieval and model processing.
- Retrieved document content and source names are redacted before model processing.
- Model output is redacted before being returned.
- Application log messages and approved audit fields are passed through PII redaction.
- If PII analysis fails, processing fails closed rather than silently accepting unredacted text.

**Known limitation:** Document content is sent to Ollama during embedding without PII redaction in the current `embed_documents.py` implementation. This requires review before using real personal information.

Presidio itself receives the original text for analysis. Its deployment and network access must remain restricted to trusted infrastructure.

## 4. Application Retention

| Data | Current behavior | Retention status |
|---|---|---|
| Conversation history | No persistent conversation-history table or storage flow identified | No stored conversations to delete |
| Authentication sessions | Expire after 12 hours | Expired records are not yet periodically purged |
| Entra authentication flows | Expire after 10 minutes | Expired flows are deleted when a new flow is saved |
| PostgreSQL documents and embeddings | Stored in PostgreSQL | No application-level retention period established |
| Application logs | Docker JSON logs rotate at 10 MB, with up to 3 files per container | Size-based rotation, not a fixed time period |

A conversation-retention job is not applicable until conversation history is persisted. If conversation storage is introduced, a retention period and scheduled deletion process must be designed before deployment.

## 5. External Provider Retention

The application code does not establish how long Groq, Microsoft Entra ID, Snowflake, or Databricks retain data in their respective services.

Provider retention, logging, and data-use policies must be checked against the organization's account configuration and applicable provider agreements before production use.

Do not interpret local application deletion as deletion from an external provider.

## 6. Security Controls

- Use synthetic personal information for development and testing.
- Keep API keys, passwords, OAuth secrets, and private keys outside source control.
- Restrict access to Presidio, Ollama, PostgreSQL, and operational data sources.
- Use read-only service identities for operational queries.
- Avoid personal information in audit fields.
- Review database backups and log storage as separate retention locations.

## 7. Outstanding Actions

- Confirm provider-specific retention policies and account settings.
- Review and redact document content before sending it to Ollama for embedding.
- Define and implement cleanup for expired authentication-session records.
- Review database backup retention.
- Revisit conversation retention if conversation history is introduced.

**Review status:** Application behavior documented from the current codebase. External provider retention periods require confirmation.
