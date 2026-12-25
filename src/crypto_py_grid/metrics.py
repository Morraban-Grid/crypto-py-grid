"""Metrics in Prometheus format. They only hold totals, never client IP addresses."""

from prometheus_client import CollectorRegistry, Counter, Gauge, Histogram

REGISTRY = CollectorRegistry()  # Leaves out the library's default process details.

HTTP_REQUESTS = Counter(
    "http_requests_total", "Responses sent.", ["route", "status"], registry=REGISTRY
)
OPEN_STREAMS = Gauge("open_streams", "Streams open now.", ["symbol"], registry=REGISTRY)
SOURCE_REQUESTS = Counter(
    "source_requests_total",
    "Calls to each price source.",
    ["source", "symbol", "result"],
    registry=REGISTRY,
)
SOURCE_SECONDS = Histogram(
    "source_request_seconds",
    "Duration of the calls to each price source.",
    ["source"],
    registry=REGISTRY,
)
