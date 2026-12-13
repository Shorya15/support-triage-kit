"""Optional: ask Claude to draft a customer update from the triage report.

Runs only when ANTHROPIC_API_KEY is set. The draft is a starting point for a
support engineer to review, never something to send unchecked.
"""

import json
import os
import urllib.request

API_URL = "https://api.anthropic.com/v1/messages"
DEFAULT_MODEL = "claude-sonnet-5-5"

PROMPT = """You are helping a technical support engineer at a SaaS company.
Below is an automated triage report for a customer issue.

Write a short, calm update to the customer (under 150 words):
1. Acknowledge the problem in plain language.
2. Say what we found, without internal jargon or guesses presented as facts.
3. Give the customer any action they should take, if one is clear from the report.
4. Say when they will hear from us next.

Then, under the heading "Internal notes", list in 3 bullets what the engineer
should verify before sending.

Triage report:
{report}
"""


def build_request(report, api_key, model=None):
    payload = {
        "model": model or os.environ.get("TRIAGE_MODEL", DEFAULT_MODEL),
        "max_tokens": 600,
        "messages": [{"role": "user", "content": PROMPT.format(report=report)}],
    }
    return urllib.request.Request(
        API_URL,
        data=json.dumps(payload).encode(),
        headers={
            "x-api-key": api_key,
            "anthropic-version": "2023-06-01",
            "content-type": "application/json",
        },
        method="POST",
    )


def draft_customer_reply(report, opener=urllib.request.urlopen):
    api_key = os.environ.get("ANTHROPIC_API_KEY")
    if not api_key:
        return None
    with opener(build_request(report, api_key), timeout=60) as resp:
        data = json.loads(resp.read().decode())
    return "".join(block.get("text", "") for block in data.get("content", []) if block.get("type") == "text")
