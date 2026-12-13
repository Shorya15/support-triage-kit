# support-triage-kit

A command-line tool that does the first 15 minutes of a technical support investigation for you.

When a customer reports "your API isn't working" or "messages aren't being delivered", a support engineer usually does the same things first: call the affected endpoints, read the status codes, dig through logs for repeated errors, and write up what they found. This tool automates that first pass and produces a Markdown report you can paste into a ticket or share with engineering.

## What it does

| Command | What it does |
| --- | --- |
| `check` | Calls a list of API endpoints from a JSON file, measures latency, and turns each failure into a likely cause and next steps (401, 403, 404, 429, 5xx, timeouts, DNS and TLS errors, slow responses). |
| `logs` | Reads a plain-text or JSON log file and groups errors that are really the same problem. IDs, emails, UUIDs and numbers are replaced with placeholders, so 400 lines become "this error happened 400 times, first at 09:14, last at 11:02". |
| `report` | Combines both into one Markdown incident report, with a checklist of what to verify next. |
| `report --ai` | Optionally asks Claude (Anthropic API) to draft a short, plain-language update for the customer, plus internal notes on what to verify before sending. |

No dependencies: it uses only the Python standard library (Python 3.9+).

## Quick start

```bash
git clone https://github.com/Shorya15/support-triage-kit.git
cd support-triage-kit

# Group the errors in the sample log
python triage.py logs sample_app.log

# Run the sample API checks (uses httpbin.org to simulate failures)
python triage.py check sample_checks.json

# Write a full report
python triage.py report --checks sample_checks.json --logs sample_app.log -o report.md

# Add an AI-drafted customer update (optional)
export ANTHROPIC_API_KEY=your-key
python triage.py report --checks sample_checks.json --logs sample_app.log -o report.md --ai
```

See [example_report.md](example_report.md) for what a report looks like.

## Example: grouping log errors

```text
$ python triage.py logs sample_app.log
15 lines, 9 errors, 3 warnings, 5 distinct patterns

    4x ERROR Failed to send push to device token <str> for user <email>: InvalidRegistration
        first 2026-11-02 09:14:03  last 2026-11-02 09:14:27
    2x ERROR SMTP <n> rejected message <uuid> to <email>: domain has no SPF record
        first 2026-11-02 09:14:12  last 2026-11-02 09:14:22
    2x ERROR Connection pool exhausted after <n> ms (active=<n>, idle=<n>)
        first 2026-11-02 09:14:20  last 2026-11-02 09:14:30
    1x FATAL Worker crashed: NullPointerException at SegmentResolver.java:<n>
        first 2026-11-02 09:14:35  last 2026-11-02 09:14:35
    3x WARN  Rate limit reached for workspace <n>, retry after <n> s
        first 2026-11-02 09:14:05  last 2026-11-02 09:14:33
```

The sample log mimics a customer engagement platform: push notifications failing on invalid device tokens, emails rejected because of a missing SPF record, a database connection pool running out, and API rate limits.

## Writing your own checks

```json
{
  "checks": [
    {
      "name": "Get user profile",
      "method": "GET",
      "url": "https://api.example.com/v1/users/me",
      "headers": { "Authorization": "Bearer ${API_TOKEN}" },
      "expected_status": 200,
      "slow_ms": 1500
    }
  ]
}
```

- `${API_TOKEN}` is read from an environment variable, so secrets never live in the config file.
- API keys and tokens in query strings are masked (`api_key=****`) in all output.
- `check` exits with code 1 if any check is critical, so it can run in a scheduled job or CI pipeline.

## How it works

| File | Role |
| --- | --- |
| `triage.py` | Command-line interface |
| `api_checker.py` | Sends requests, measures latency, handles HTTP and network errors |
| `diagnosis.py` | Rules that map a status code or error to likely causes and next steps |
| `log_analyzer.py` | Parses log lines, normalizes messages into signatures, groups and ranks them |
| `report.py` | Builds the Markdown report |
| `ai_assist.py` | Optional call to the Anthropic Messages API for a draft customer update |

## Tests

```bash
python -m unittest -v
```

21 tests cover the diagnosis rules, API checks (with a fake HTTP layer, so they run offline), log parsing and grouping, the report, and the AI request. They run on every push via GitHub Actions.

## Ideas for next steps

- Read the `Retry-After` header and suggest the exact wait time
- Export results as JSON for dashboards
- Add checks for email deliverability (SPF, DKIM, DMARC DNS records)

## License

MIT
