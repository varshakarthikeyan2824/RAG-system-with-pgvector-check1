# Day 33 – Observability

## 1. OpenTelemetry and Jaeger

Instrumented the FastAPI application using OpenTelemetry.

Implemented tracing for:
- FastAPI HTTP requests.
- MCP requests and tool execution.
- RAG document retrieval.
- Groq model calls using GenAI semantic conventions.
- Groundedness and citation validation.

Sensitive information:
- Prompt text, retrieved document content and model responses are not recorded as span attributes.
- API keys and credentials are not recorded in traces.

Jaeger:
- Ran Jaeger using one Docker Compose service/container.
- Jaeger UI: http://localhost:16686
- Verified the distributed trace for POST /ask.

Observed spans:
- water-rag-api POST /ask
- water-rag-mcp POST /mcp
- mcp.search_knowledge
- rag.retrieval
- chat (model call)
- rag.groundedness

Result: API, MCP, retrieval, model and groundedness spans were visible in the same trace.

## 2. LangSmith – Day 12 LangGraph agent

Configured LangSmith Developer plan using a Personal Access Token and the AWS regional endpoint.

Project: water-rag-day33

Executed the existing trace_demo.py using a scripted fake model and synthetic data.

Observed execution:
1. Initial model call.
2. search_docs tool call.
3. Final model call.

LangSmith dashboard verification:
- Trace count: 1
- Successful traces: 1
- Failed traces: 0
- Cost: $0.00

Result: Successfully traced the existing Day 12 LangGraph agent without making a real model API call.

## 3. Jaeger vs LangSmith

| Feature | Jaeger | LangSmith |
|---|---|---|
| Main purpose | Distributed system tracing | LLM and agent tracing |
| FastAPI requests | Yes | Not the primary focus |
| MCP requests and tools | Yes | Agent tool calls |
| Retrieval and model spans | Yes | Yes, when traced |
| LangGraph execution | Not automatically | Shows agent execution and steps |
| Prompt/output inspection | Not recorded in our setup | Available when captured |
| Deployment | Self-hosted locally | Hosted Developer plan |

Jaeger is useful for identifying latency and failures across application services.

LangSmith is useful for understanding the internal execution of LLM applications and agent workflows.

## 4. Langfuse – Theoretical understanding

Langfuse is an open-source LLM observability platform.

- It can be self-hosted.
- It supports tracing and monitoring LLM applications.
- Its self-hosted architecture requires PostgreSQL, ClickHouse, Redis and blob storage.
- These infrastructure requirements make it too resource-intensive for this laptop lab.

Therefore, Langfuse was covered theoretically and not installed.

## 5. Service-Level Indicators (SLIs) and alert thresholds

These are initial proposed lab thresholds, not alerts already deployed.

| SLI | Measurement | Alert threshold |
|---|---|---|
| Latency | p95 POST /ask response time | Above 10 seconds for 5 minutes |
| Error rate | HTTP 5xx responses / total POST /ask requests | Above 5% for 5 minutes |
| Groundedness failures | Failed citation-groundedness checks / completed groundedness checks | Above 10% for 10 minutes |

Groundedness note:
The current metric checks citation validity. It does not independently prove semantic factual correctness. Requests that return before groundedness validation are not included in this denominator.

## 6. Final outcome

Completed:
- FastAPI OpenTelemetry instrumentation.
- GenAI model spans.
- MCP and RAG tracing.
- Prompt-data exclusion.
- Jaeger deployment and trace verification.
- LangSmith tracing of the Day 12 LangGraph agent.
- Jaeger and LangSmith comparison.
- Langfuse theoretical explanation.
- Three SLIs and proposed alert thresholds.

The report documents the implementation and verification evidence for Day 33.
