"""OpenTelemetry setup for the Water Utility RAG services."""

import logging
import os
from functools import wraps

from opentelemetry import trace
from opentelemetry.exporter.otlp.proto.grpc.trace_exporter import OTLPSpanExporter
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import BatchSpanProcessor

logger = logging.getLogger(__name__)

_provider: TracerProvider | None = None


def configure_telemetry(service_name: str):
    """Configure tracing, exporting only when an OTLP endpoint is provided."""
    global _provider

    if _provider is None:
        resource = Resource.create({"service.name": service_name})
        provider = TracerProvider(resource=resource)

        endpoint = os.getenv("OTEL_EXPORTER_OTLP_ENDPOINT")
        if endpoint:
            exporter = OTLPSpanExporter(
                endpoint=endpoint,
                insecure=endpoint.startswith("http://"),
            )
            provider.add_span_processor(BatchSpanProcessor(exporter))
            logger.info("OpenTelemetry tracing exporter configured")
        else:
            logger.info("OpenTelemetry exporter not configured")

        trace.set_tracer_provider(provider)
        _provider = provider

    return trace.get_tracer(service_name)


def trace_async_tool(tool_name: str):
    """Trace an MCP tool without recording its input or output."""

    def decorator(func):
        @wraps(func)
        async def wrapper(*args, **kwargs):
            tracer = trace.get_tracer("water-rag-mcp")

            with tracer.start_as_current_span(f"mcp.{tool_name}") as span:
                span.set_attribute("mcp.tool.name", tool_name)

                try:
                    result = await func(*args, **kwargs)
                except Exception:
                    span.set_attribute("mcp.tool.success", False)
                    raise

                span.set_attribute("mcp.tool.success", True)
                return result

        return wrapper

    return decorator
