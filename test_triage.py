"""Tests run offline: HTTP calls go to a fake opener instead of the network."""

import io
import json
import os
import unittest
import urllib.error
from unittest import mock

import ai_assist
from api_checker import mask_secrets, run_check
from diagnosis import diagnose
from log_analyzer import analyze, parse_line, signature_of
from report import build_report


class FakeResponse(io.BytesIO):
    def __init__(self, status, body=b"{}"):
        super().__init__(body)
        self.status = status

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


def opener_returning(status, body=b"{}"):
    def opener(request, timeout=None):
        if status >= 400:
            raise urllib.error.HTTPError(request.full_url, status, "err", {}, io.BytesIO(body))
        return FakeResponse(status, body)
    return opener


def opener_raising(exc):
    def opener(request, timeout=None):
        raise exc
    return opener


class DiagnosisTests(unittest.TestCase):
    def test_healthy(self):
        self.assertEqual(diagnose(200, latency_ms=80).severity, "ok")

    def test_slow_but_correct_is_warning(self):
        d = diagnose(200, latency_ms=2500)
        self.assertEqual(d.severity, "warning")
        self.assertIn("slow", d.summary)

    def test_unauthorized(self):
        d = diagnose(401)
        self.assertEqual(d.severity, "critical")
        self.assertTrue(any("token" in s.lower() for s in d.next_steps))

    def test_rate_limit_mentions_retry_after(self):
        self.assertTrue(any("Retry-After" in s for s in diagnose(429).next_steps))

    def test_unknown_5xx_falls_back_to_500(self):
        self.assertIn("Internal server error", diagnose(599).summary)

    def test_dns_error(self):
        self.assertIn("DNS", diagnose(error="[Errno -2] Name or service not known").summary)

    def test_timeout_error(self):
        self.assertIn("timeout", diagnose(error="timed out").summary.lower())


class ApiCheckerTests(unittest.TestCase):
    def test_success(self):
        r = run_check({"name": "ok", "url": "https://x.test/health"}, opener=opener_returning(200))
        self.assertEqual((r.status, r.diagnosis.severity), (200, "ok"))

    def test_http_error_is_diagnosed(self):
        r = run_check({"name": "auth", "url": "https://x.test/me"},
                      opener=opener_returning(401, b'{"error":"invalid token"}'))
        self.assertEqual(r.status, 401)
        self.assertIn("invalid token", r.response_snippet)

    def test_network_error(self):
        r = run_check({"url": "https://nowhere.test"},
                      opener=opener_raising(urllib.error.URLError("Name or service not known")))
        self.assertIsNone(r.status)
        self.assertIn("DNS", r.diagnosis.summary)

    def test_env_vars_expand_into_headers(self):
        seen = {}

        def opener(request, timeout=None):
            seen.update(request.headers)
            return FakeResponse(200)

        with mock.patch.dict(os.environ, {"MY_TOKEN": "abc123"}):
            run_check({"url": "https://x.test", "headers": {"Authorization": "Bearer ${MY_TOKEN}"}}, opener=opener)
        self.assertEqual(seen["Authorization"], "Bearer abc123")

    def test_secrets_masked_in_url(self):
        self.assertEqual(mask_secrets("https://x.test/?api_key=SECRET&page=2"),
                         "https://x.test/?api_key=****&page=2")


class LogAnalyzerTests(unittest.TestCase):
    def test_signature_hides_changing_parts(self):
        a = signature_of("Failed to send push to device token 'abc' for user a@x.com: InvalidRegistration")
        b = signature_of("Failed to send push to device token 'xyz' for user b@y.org: InvalidRegistration")
        self.assertEqual(a, b)

    def test_uuid_and_numbers(self):
        s = signature_of("message 5c1f0f7e-2f6a-4a5e-9c0b-3f4e7d2a1b90 failed after 300 ms")
        self.assertEqual(s, "message <uuid> failed after <n> ms")

    def test_parse_plain_line(self):
        ts, level, msg, src = parse_line("2026-11-02 09:14:20 ERROR [db] Connection pool exhausted")
        self.assertEqual((ts, level, src), ("2026-11-02 09:14:20", "ERROR", "db"))
        self.assertEqual(msg, "Connection pool exhausted")

    def test_parse_json_line(self):
        line = json.dumps({"timestamp": "t1", "level": "error", "service": "db", "message": "boom"})
        self.assertEqual(parse_line(line), ("t1", "ERROR", "boom", "db"))

    def test_grouping_and_ranking(self):
        lines = [
            "2026-01-01 10:00:00 ERROR [push] Failed for user a@x.com",
            "2026-01-01 10:00:05 ERROR [push] Failed for user b@x.com",
            "2026-01-01 10:00:07 WARN [api] Slow request 900 ms",
            "2026-01-01 10:00:09 ERROR [db] Pool exhausted",
            "2026-01-01 10:00:10 INFO [api] ok",
        ]
        totals, groups = analyze(lines)
        self.assertEqual(totals, {"lines": 5, "errors": 3, "warnings": 1})
        self.assertEqual(groups[0].count, 2)
        self.assertEqual(groups[0].first_seen, "2026-01-01 10:00:00")
        self.assertEqual(groups[0].last_seen, "2026-01-01 10:00:05")
        self.assertEqual(groups[-1].level, "WARN")

    def test_sample_log(self):
        here = os.path.dirname(__file__)
        with open(os.path.join(here, "sample_app.log"), encoding="utf-8") as f:
            totals, groups = analyze(f)
        self.assertEqual(groups[0].count, 4)  # the push InvalidRegistration error
        self.assertIn("InvalidRegistration", groups[0].signature)


class ReportTests(unittest.TestCase):
    def test_report_contains_sections(self):
        ok = run_check({"name": "health", "url": "https://x.test"}, opener=opener_returning(200))
        bad = run_check({"name": "events", "url": "https://x.test/e"}, opener=opener_returning(429))
        totals, groups = analyze(["2026-01-01 10:00:00 ERROR [db] Pool exhausted"])
        text = build_report("Customer X", [ok, bad], totals, groups)
        self.assertIn("Overall status: **Critical**", text)
        self.assertIn("| PASS | health |", text)
        self.assertIn("- [ ] Read the Retry-After header", text)
        self.assertIn("## Log analysis", text)


class AiAssistTests(unittest.TestCase):
    def test_skipped_without_key(self):
        with mock.patch.dict(os.environ, {}, clear=True):
            self.assertIsNone(ai_assist.draft_customer_reply("report"))

    def test_request_and_parsing(self):
        captured = {}

        def opener(request, timeout=None):
            captured["headers"] = dict(request.header_items())
            captured["body"] = json.loads(request.data)
            body = {"content": [{"type": "text", "text": "Hi, we found the issue."}]}
            return FakeResponse(200, json.dumps(body).encode())

        with mock.patch.dict(os.environ, {"ANTHROPIC_API_KEY": "k"}, clear=True):
            reply = ai_assist.draft_customer_reply("the report", opener=opener)
        self.assertEqual(reply, "Hi, we found the issue.")
        self.assertEqual(captured["headers"]["X-api-key"], "k")
        self.assertIn("the report", captured["body"]["messages"][0]["content"])


if __name__ == "__main__":
    unittest.main()
