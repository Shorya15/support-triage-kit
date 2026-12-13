"""Turn a failed API check into a likely cause and next steps.

These rules are the kind of first-pass checklist a support engineer runs
before escalating a ticket to engineering.
"""

from dataclasses import dataclass, field


@dataclass
class Diagnosis:
    severity: str  # "ok", "warning" or "critical"
    summary: str
    likely_causes: list = field(default_factory=list)
    next_steps: list = field(default_factory=list)


STATUS_RULES = {
    400: Diagnosis(
        "warning",
        "Bad request: the server rejected the payload or parameters.",
        ["Missing or misspelled required field", "Wrong data type or date format",
         "Invalid JSON body"],
        ["Compare the request body with the API docs field by field",
         "Validate the JSON before sending", "Check the error message in the response body"],
    ),
    401: Diagnosis(
        "critical",
        "Unauthorized: the credentials were missing or not accepted.",
        ["API key or token missing from the request", "Token expired or revoked",
         "Key from a different environment or region (e.g. test vs. live)"],
        ["Confirm the Authorization header is present and correctly formatted",
         "Generate a fresh token and retry", "Check the key belongs to the right workspace or data center"],
    ),
    403: Diagnosis(
        "critical",
        "Forbidden: the credentials are valid but lack permission.",
        ["Key does not have the required scope or role", "IP allow-list blocks the caller",
         "Feature not enabled on the customer's plan"],
        ["Check the key's scopes and the user's role", "Check IP allow-list settings",
         "Confirm the feature is enabled for this account"],
    ),
    404: Diagnosis(
        "warning",
        "Not found: the endpoint or resource does not exist.",
        ["Typo or wrong API version in the URL", "Resource ID does not exist or was deleted",
         "Wrong base URL for the customer's region"],
        ["Check the URL path and API version", "Look up the resource ID in the dashboard",
         "Confirm the correct regional base URL"],
    ),
    408: Diagnosis(
        "warning",
        "Request timeout: the server gave up waiting for the request.",
        ["Slow network between client and server", "Very large payload"],
        ["Retry with backoff", "Reduce payload size or batch smaller"],
    ),
    429: Diagnosis(
        "warning",
        "Too many requests: the caller hit a rate limit.",
        ["Burst of requests above the plan's limit", "Retry loop without backoff"],
        ["Read the Retry-After header and wait before retrying",
         "Add exponential backoff", "Spread bulk jobs over time or request a higher limit"],
    ),
    500: Diagnosis(
        "critical",
        "Internal server error: the request reached the server but it failed.",
        ["Bug or unhandled input on the server side", "Downstream dependency failing"],
        ["Capture the request ID, timestamp and payload", "Check service logs for the request ID",
         "Escalate to engineering with reproduction steps"],
    ),
    502: Diagnosis(
        "critical",
        "Bad gateway: a proxy or load balancer got an invalid upstream response.",
        ["Upstream service crashed or is restarting", "Deployment in progress"],
        ["Check the status page and recent deployments", "Retry after a short wait"],
    ),
    503: Diagnosis(
        "critical",
        "Service unavailable: the server is overloaded or under maintenance.",
        ["Planned maintenance", "Capacity problem or outage"],
        ["Check the status page", "Retry with backoff", "Open an incident if it persists"],
    ),
    504: Diagnosis(
        "critical",
        "Gateway timeout: an upstream service took too long to respond.",
        ["Slow database query or dependency", "Request does too much work synchronously"],
        ["Check latency dashboards for the upstream service", "Escalate with timestamps and request IDs"],
    ),
}

ERROR_RULES = [
    ("timed out", Diagnosis(
        "critical", "No response before the timeout.",
        ["Server is down or overloaded", "Firewall silently dropping traffic"],
        ["Check the status page", "Try the same call from another network", "Increase the timeout only if the endpoint is known to be slow"],
    )),
    ("name or service not known", Diagnosis(
        "critical", "DNS lookup failed: the host name could not be resolved.",
        ["Typo in the host name", "DNS outage or wrong internal DNS"],
        ["Check the host name spelling", "Run nslookup or dig on the host"],
    )),
    ("nodename nor servname", Diagnosis(
        "critical", "DNS lookup failed: the host name could not be resolved.",
        ["Typo in the host name", "DNS outage"],
        ["Check the host name spelling", "Run nslookup or dig on the host"],
    )),
    ("certificate", Diagnosis(
        "critical", "TLS/SSL certificate problem.",
        ["Expired or self-signed certificate", "Clock skew on the client machine"],
        ["Inspect the certificate with openssl s_client", "Check the client's system time"],
    )),
    ("connection refused", Diagnosis(
        "critical", "Connection refused: nothing is listening on that host and port.",
        ["Service is stopped", "Wrong port"],
        ["Confirm the service is running", "Check the port number"],
    )),
]


def diagnose(status=None, error=None, latency_ms=None, expected_status=200, slow_ms=1500):
    """Return a Diagnosis for one API check result."""
    if error:
        text = str(error).lower()
        for needle, rule in ERROR_RULES:
            if needle in text:
                return rule
        return Diagnosis("critical", f"Request failed before a response: {error}",
                         ["Network problem between client and server"],
                         ["Retry from another network", "Check the status page"])

    if status == expected_status or (status is not None and expected_status is None and status < 400):
        if latency_ms is not None and latency_ms > slow_ms:
            return Diagnosis("warning", f"Response was correct but slow ({latency_ms:.0f} ms).",
                             ["Server under load", "Large response payload"],
                             ["Check latency trends", "Use pagination or filters"])
        return Diagnosis("ok", "Healthy.")

    if status in STATUS_RULES:
        return STATUS_RULES[status]
    if status is not None and 500 <= status < 600:
        return STATUS_RULES[500]
    return Diagnosis("warning", f"Unexpected status {status} (expected {expected_status}).",
                     ["Endpoint behaviour changed", "Check expected status in the config"],
                     ["Compare with the API docs", "Inspect the response body"])
