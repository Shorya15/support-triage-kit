"""Write check and log results as a Markdown incident report."""

from datetime import datetime, timezone

ICONS = {"ok": "PASS", "warning": "WARN", "critical": "FAIL"}


def _overall(results, groups):
    if any(r.diagnosis.severity == "critical" for r in results) or any(g.level != "WARN" for g in groups):
        return "Critical"
    if any(r.diagnosis.severity == "warning" for r in results) or groups:
        return "Degraded"
    return "Healthy"


def build_report(title, results=(), log_totals=None, groups=(), top=10, ai_reply=None):
    results, groups = list(results), list(groups)
    now = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    out = [f"# {title}", "", f"Generated {now}. Overall status: **{_overall(results, groups)}**.", ""]

    if results:
        out += ["## API checks", "", "| Result | Check | Request | Status | Latency | Finding |",
                "| --- | --- | --- | --- | --- | --- |"]
        for r in results:
            latency = f"{r.latency_ms:.0f} ms" if r.latency_ms is not None else "-"
            status = r.status if r.status is not None else "no response"
            out.append(f"| {ICONS[r.diagnosis.severity]} | {r.name} | `{r.method} {r.url}` | "
                       f"{status} | {latency} | {r.diagnosis.summary} |")
        problems = [r for r in results if r.diagnosis.severity != "ok"]
        if problems:
            out += ["", "### What to check next", ""]
            for r in problems:
                out.append(f"**{r.name}**: {r.diagnosis.summary}")
                out.append("")
                out.append("- Likely causes: " + "; ".join(r.diagnosis.likely_causes))
                out += [f"- [ ] {step}" for step in r.diagnosis.next_steps]
                if r.response_snippet:
                    out.append(f"- Response body: `{r.response_snippet[:160]}`")
                out.append("")

    if log_totals is not None:
        out += ["## Log analysis", "",
                f"{log_totals['lines']} lines read, {log_totals['errors']} errors and "
                f"{log_totals['warnings']} warnings in {len(groups)} distinct patterns.", ""]
        if groups:
            out += ["| Level | Count | First seen | Last seen | Pattern |", "| --- | --- | --- | --- | --- |"]
            for g in groups[:top]:
                pattern = g.signature.replace("|", "\\|")
                out.append(f"| {g.level} | {g.count} | {g.first_seen or '-'} | {g.last_seen or '-'} | `{pattern}` |")
            out += ["", "Example of the most frequent error:", "", f"> {groups[0].example}", ""]

    if ai_reply:
        out += ["## Draft customer update (AI-generated, review before sending)", "", ai_reply.strip(), ""]

    return "\n".join(out).rstrip() + "\n"
