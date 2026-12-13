"""support-triage-kit: first-pass triage for API and log issues.

Usage:
    python triage.py check  sample_checks.json
    python triage.py logs   sample_app.log
    python triage.py report --checks sample_checks.json --logs sample_app.log -o report.md [--ai]
"""

import argparse
import sys

from ai_assist import draft_customer_reply
from api_checker import load_checks, run_checks
from log_analyzer import analyze_file
from report import build_report


def print_checks(results):
    for r in results:
        label = {"ok": "PASS", "warning": "WARN", "critical": "FAIL"}[r.diagnosis.severity]
        latency = f"{r.latency_ms:.0f} ms" if r.latency_ms is not None else "-"
        print(f"[{label}] {r.name:<28} {str(r.status or 'no response'):<12} {latency:>8}  {r.diagnosis.summary}")
        if r.diagnosis.severity != "ok":
            for step in r.diagnosis.next_steps:
                print(f"         -> {step}")


def print_logs(totals, groups, top):
    print(f"{totals['lines']} lines, {totals['errors']} errors, {totals['warnings']} warnings, "
          f"{len(groups)} distinct patterns\n")
    for g in groups[:top]:
        print(f"{g.count:>5}x {g.level:<5} {g.signature}")
        if g.first_seen:
            print(f"        first {g.first_seen}  last {g.last_seen}")


def main(argv=None):
    parser = argparse.ArgumentParser(description="First-pass triage for API and log issues.")
    sub = parser.add_subparsers(dest="command", required=True)

    p_check = sub.add_parser("check", help="run API checks from a JSON file")
    p_check.add_argument("config")

    p_logs = sub.add_parser("logs", help="group errors in a log file")
    p_logs.add_argument("logfile")
    p_logs.add_argument("--top", type=int, default=10)
    p_logs.add_argument("--errors-only", action="store_true")

    p_rep = sub.add_parser("report", help="write a Markdown incident report")
    p_rep.add_argument("--checks")
    p_rep.add_argument("--logs")
    p_rep.add_argument("--title", default="Triage report")
    p_rep.add_argument("--top", type=int, default=10)
    p_rep.add_argument("-o", "--output", help="file to write (default: print)")
    p_rep.add_argument("--ai", action="store_true", help="add a draft customer reply (needs ANTHROPIC_API_KEY)")

    args = parser.parse_args(argv)

    if args.command == "check":
        results = run_checks(load_checks(args.config))
        print_checks(results)
        return 1 if any(r.diagnosis.severity == "critical" for r in results) else 0

    if args.command == "logs":
        totals, groups = analyze_file(args.logfile, include_warnings=not args.errors_only)
        print_logs(totals, groups, args.top)
        return 0

    if not (args.checks or args.logs):
        parser.error("report needs --checks, --logs or both")
    results = run_checks(load_checks(args.checks)) if args.checks else []
    totals, groups = analyze_file(args.logs) if args.logs else (None, [])
    text = build_report(args.title, results, totals, groups, args.top)
    if args.ai:
        reply = draft_customer_reply(text)
        if reply:
            text = build_report(args.title, results, totals, groups, args.top, ai_reply=reply)
        else:
            print("Skipping AI draft: set ANTHROPIC_API_KEY to enable it.", file=sys.stderr)
    if args.output:
        with open(args.output, "w", encoding="utf-8") as f:
            f.write(text)
        print(f"Report written to {args.output}")
    else:
        print(text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
