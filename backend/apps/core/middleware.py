from time import monotonic

from prometheus_client import Counter, Histogram

REQUESTS = Counter(
    "runcodes_http_requests",
    "Django responses by route and status",
    ["route", "status"],
)
LATENCY = Histogram(
    "runcodes_http_request_duration_seconds",
    "Django response latency",
    ["route"],
)


class RequestMetricsMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        start = monotonic()
        response = self.get_response(request)
        match = request.resolver_match
        route = match.view_name if match else "unmatched"
        if route != "metrics":
            REQUESTS.labels(route, response.status_code).inc()
            LATENCY.labels(route).observe(monotonic() - start)
        return response
