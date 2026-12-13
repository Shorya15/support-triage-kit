"""Group error lines in a log file by their underlying pattern.

Two errors like "Payment 4821 failed for user a@b.com" and
"Payment 9913 failed for user c@d.com" are the same problem. Replacing the
changing parts (ids, emails, numbers) with placeholders gives one "signature"
per problem, so a support engineer sees "this error happened 340 times"
instead of 340 separate lines.
"""

import json
import re
from collections import OrderedDict
from dataclasses import dataclass, field

LEVEL_PATTERN = re.compile(r"\b(TRACE|DEBUG|INFO|WARN|WARNING|ERROR|FATAL|CRITICAL)\b", re.I)
TIMESTAMP_PATTERN = re.compile(r"\d{4}-\d{2}-\d{2}[T ]\d{2}:\d{2}:\d{2}")

# Order matters: specific patterns first, plain numbers last.
NORMALIZERS = [
    (re.compile(r"\b[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}\b", re.I), "<uuid>"),
    (re.compile(r"[\w.+-]+@[\w-]+\.[\w.]+"), "<email>"),
    (re.compile(r"\b\d{1,3}(?:\.\d{1,3}){3}\b"), "<ip>"),
    (re.compile(r"https?://\S+"), "<url>"),
    (re.compile(r"\b0x[0-9a-f]+\b", re.I), "<hex>"),
    (re.compile(r"\b[0-9a-f]{16,}\b", re.I), "<hex>"),
    (re.compile(r"'[^']*'|\"[^\"]*\""), "<str>"),
    (re.compile(r"\b\d+(?:\.\d+)?\b"), "<n>"),
]

ERROR_LEVELS = {"ERROR", "FATAL", "CRITICAL"}
WARN_LEVELS = {"WARN", "WARNING"}


@dataclass
class ErrorGroup:
    signature: str
    level: str
    count: int = 0
    first_seen: str = ""
    last_seen: str = ""
    example: str = ""
    sources: set = field(default_factory=set)


def signature_of(message):
    text = message.strip()
    for pattern, placeholder in NORMALIZERS:
        text = pattern.sub(placeholder, text)
    return re.sub(r"\s+", " ", text)


def parse_line(line):
    """Return (timestamp, level, message, source) for a plain-text or JSON log line."""
    line = line.strip()
    if not line:
        return None
    if line.startswith("{"):
        try:
            obj = json.loads(line)
            level = str(obj.get("level") or obj.get("severity") or "").upper()
            msg = str(obj.get("message") or obj.get("msg") or "")
            ts = str(obj.get("timestamp") or obj.get("time") or obj.get("ts") or "")
            src = str(obj.get("service") or obj.get("logger") or "")
            return ts, level, msg, src
        except json.JSONDecodeError:
            pass
    ts_match = TIMESTAMP_PATTERN.search(line)
    level_match = LEVEL_PATTERN.search(line)
    ts = ts_match.group(0) if ts_match else ""
    level = level_match.group(1).upper() if level_match else ""
    msg = line[level_match.end():].lstrip(" :-]") if level_match else line
    src_match = re.match(r"\[([\w.-]+)\]", msg)
    src = ""
    if src_match:
        src = src_match.group(1)
        msg = msg[src_match.end():].lstrip(" :-")
    return ts, level, msg, src


def analyze(lines, include_warnings=True):
    groups = OrderedDict()
    totals = {"lines": 0, "errors": 0, "warnings": 0}
    for raw in lines:
        parsed = parse_line(raw)
        if not parsed:
            continue
        totals["lines"] += 1
        ts, level, msg, src = parsed
        if level == "WARNING":
            level = "WARN"
        if level in ERROR_LEVELS:
            totals["errors"] += 1
        elif level in WARN_LEVELS and include_warnings:
            totals["warnings"] += 1
        else:
            continue
        sig = signature_of(msg)
        key = (level, sig)
        group = groups.get(key)
        if group is None:
            group = groups[key] = ErrorGroup(signature=sig, level=level, first_seen=ts, example=msg.strip())
        group.count += 1
        if ts:
            group.first_seen = min(group.first_seen or ts, ts)
            group.last_seen = max(group.last_seen or ts, ts)
        if src:
            group.sources.add(src)
    ranked = sorted(groups.values(), key=lambda g: (g.level not in ERROR_LEVELS, -g.count))
    return totals, ranked


def analyze_file(path, include_warnings=True):
    with open(path, encoding="utf-8", errors="replace") as f:
        return analyze(f, include_warnings)
