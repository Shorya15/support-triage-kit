"""Run a list of API checks from a JSON file and diagnose each result."""

import json
import os
import re
import time
import urllib.error
import urllib.request
from dataclasses import dataclass

from diagnosis import Diagnosis, diagnose


@dataclass
class CheckResult:
    name: str
    method: str
    url: str
    status: object
    latency_ms: object
    diagnosis: Diagnosis
    response_snippet: str = ""


ENV_PATTERN = re.compile(r"\$\{([A-Z0-9_]+)\}")


def expand_env(value):
    """Replace ${VAR} with environment values so secrets stay out of the config file."""
    if isinstance(value, str):
        return ENV_PATTERN.sub(lambda m: os.environ.get(m.group(1), ""), value)
    if isinstance(value, dict):
        return {k: expand_env(v) for k, v in value.items()}
    return value


def mask_secrets(url):
    """Hide api keys and tokens that appear in query strings before printing a URL."""
    return re.sub(r"(?i)((?:api[_-]?key|token|secret|password)=)[^&]+", r"\1****", url)


def load_checks(path):
    with open(path, encoding="utf-8") as f:
        data = json.load(f)
    return data["checks"] if isinstance(data, dict) else data


def run_check(check, opener=urllib.request.urlopen, timeout=10, slow_ms=1500):
    method = check.get("method", "GET").upper()
    url = expand_env(check["url"])
    headers = expand_env(check.get("headers", {}))
    body = check.get("body")
    data = json.dumps(expand_env(body)).encode() if body is not None else None
    if data is not None:
        headers.setdefault("Content-Type", "application/json")
    expected = check.get("expected_status", 200)

    request = urllib.request.Request(url, data=data, headers=headers, method=method)
    start = time.perf_counter()
    status, error, snippet = None, None, ""
    try:
        with opener(request, timeout=check.get("timeout", timeout)) as resp:
            status = resp.status
            snippet = resp.read(300).decode("utf-8", "replace")
    except urllib.error.HTTPError as e:
        status = e.code
        try:
            snippet = e.read(300).decode("utf-8", "replace")
        except Exception:
            snippet = ""
    except Exception as e:  # network errors, DNS, TLS, timeouts
        error = getattr(e, "reason", e)
    latency = (time.perf_counter() - start) * 1000

    return CheckResult(
        name=check.get("name", url),
        method=method,
        url=mask_secrets(url),
        status=status,
        latency_ms=None if error else latency,
        diagnosis=diagnose(status, error, latency, expected, check.get("slow_ms", slow_ms)),
        response_snippet=snippet.strip(),
    )


def run_checks(checks, opener=urllib.request.urlopen):
    return [run_check(c, opener=opener) for c in checks]
