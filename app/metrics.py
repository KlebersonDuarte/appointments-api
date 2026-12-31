from collections.abc import Iterator
from contextlib import contextmanager

from fastapi import FastAPI
from prometheus_client import CollectorRegistry, start_http_server
from prometheus_fastapi_instrumentator import Instrumentator

HEALTH_ROUTES = ["^/livez$", "^/readyz$", "^/health$"]


def measure_requests(app: FastAPI) -> CollectorRegistry:
    registry = CollectorRegistry()
    Instrumentator(
        registry=registry,
        excluded_handlers=HEALTH_ROUTES,
        should_group_status_codes=False,
    ).instrument(app, latency_lowr_buckets=(0.05, 0.1, 0.25, 0.5, 1, 2.5))
    return registry


@contextmanager
def metrics_server(port: int | None, registry: CollectorRegistry) -> Iterator[None]:
    if port is None:
        yield
        return

    server, thread = start_http_server(port, registry=registry)
    try:
        yield
    finally:
        server.shutdown()
        server.server_close()
        thread.join()
