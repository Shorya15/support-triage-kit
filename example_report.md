# Example triage report (API responses simulated for this example)

Generated 2026-12-13 10:44 UTC. Overall status: **Critical**.

## API checks

| Result | Check | Request | Status | Latency | Finding |
| --- | --- | --- | --- | --- | --- |
| PASS | Public health endpoint | `GET https://httpbin.org/status/200` | 200 | 0 ms | Healthy. |
| FAIL | Get user profile | `GET https://httpbin.org/bearer` | 401 | 0 ms | Unauthorized: the credentials were missing or not accepted. |
| WARN | Track event (rate limited) | `POST https://httpbin.org/status/429` | 429 | 0 ms | Too many requests: the caller hit a rate limit. |
| WARN | Slow report export | `GET https://httpbin.org/delay/2` | 200 | 2050 ms | Response was correct but slow (2050 ms). |
| FAIL | Campaign service | `GET https://httpbin.org/status/503` | 503 | 0 ms | Service unavailable: the server is overloaded or under maintenance. |

### What to check next

**Get user profile**: Unauthorized: the credentials were missing or not accepted.

- Likely causes: API key or token missing from the request; Token expired or revoked; Key from a different environment or region (e.g. test vs. live)
- [ ] Confirm the Authorization header is present and correctly formatted
- [ ] Generate a fresh token and retry
- [ ] Check the key belongs to the right workspace or data center
- Response body: `{"error":"invalid_token"}`

**Track event (rate limited)**: Too many requests: the caller hit a rate limit.

- Likely causes: Burst of requests above the plan's limit; Retry loop without backoff
- [ ] Read the Retry-After header and wait before retrying
- [ ] Add exponential backoff
- [ ] Spread bulk jobs over time or request a higher limit
- Response body: `{"error":"simulated"}`

**Slow report export**: Response was correct but slow (2050 ms).

- Likely causes: Server under load; Large response payload
- [ ] Check latency trends
- [ ] Use pagination or filters
- Response body: `{"ok":true}`

**Campaign service**: Service unavailable: the server is overloaded or under maintenance.

- Likely causes: Planned maintenance; Capacity problem or outage
- [ ] Check the status page
- [ ] Retry with backoff
- [ ] Open an incident if it persists
- Response body: `{"error":"simulated"}`

## Log analysis

15 lines read, 9 errors and 3 warnings in 5 distinct patterns.

| Level | Count | First seen | Last seen | Pattern |
| --- | --- | --- | --- | --- |
| ERROR | 4 | 2026-11-02 09:14:03 | 2026-11-02 09:14:27 | `Failed to send push to device token <str> for user <email>: InvalidRegistration` |
| ERROR | 2 | 2026-11-02 09:14:12 | 2026-11-02 09:14:22 | `SMTP <n> rejected message <uuid> to <email>: domain has no SPF record` |
| ERROR | 2 | 2026-11-02 09:14:20 | 2026-11-02 09:14:30 | `Connection pool exhausted after <n> ms (active=<n>, idle=<n>)` |
| FATAL | 1 | 2026-11-02 09:14:35 | 2026-11-02 09:14:35 | `Worker crashed: NullPointerException at SegmentResolver.java:<n>` |
| WARN | 3 | 2026-11-02 09:14:05 | 2026-11-02 09:14:33 | `Rate limit reached for workspace <n>, retry after <n> s` |

Example of the most frequent error:

> Failed to send push to device token 'f3a9c1e2b7d84410a0c9' for user priya@example.com: InvalidRegistration
