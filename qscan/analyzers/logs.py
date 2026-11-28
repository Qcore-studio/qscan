"""Log error/warning aggregation and normalization."""

import re
from collections import OrderedDict
from pathlib import Path
from typing import List, Tuple

from ..config import Config
from ..models import FileMetrics, Issue


ERROR_RE = re.compile(r"(?i)\b(fatal|critical|panic|error|exception|traceback|failed|failure)\b")
WARNING_RE = re.compile(r"(?i)\b(warn(?:ing)?|deprecated|timeout|retry|slow)\b")
IGNORE_RE = re.compile(r"(?i)\b(no errors?|error_count\s*[=:]\s*0|0 errors?)\b")
TIMESTAMP_RE = re.compile(r"^\s*(?:\[)?\d{4}[-/]\d{1,2}[-/]\d{1,2}[T\s][\d:.+,Z-]+(?:\])?\s*")


def _signature(line: str) -> str:
    value = TIMESTAMP_RE.sub("", line.strip())
    value = re.sub(r"\b[0-9a-f]{8}-[0-9a-f-]{27,}\b", "<uuid>", value, flags=re.I)
    value = re.sub(r"\b0x[0-9a-f]+\b", "<hex>", value, flags=re.I)
    value = re.sub(r"\b\d+(?:\.\d+)?\b", "<n>", value)
    value = re.sub(r"\s+", " ", value)
    return value[:300]


def analyze_log(path: Path, relative: str, text: str, config: Config) -> Tuple[List[Issue], FileMetrics]:
    lines = text.splitlines()
    metrics = FileMetrics(
        path=relative, language="Log", lines=len(lines), code_lines=0,
        comment_lines=0, blank_lines=sum(1 for line in lines if not line.strip()), is_log=True,
    )
    groups: "OrderedDict[Tuple[str, str], Dict[str, object]]" = OrderedDict()
    for number, line in enumerate(lines, 1):
        if IGNORE_RE.search(line):
            continue
        severity = ""
        if ERROR_RE.search(line):
            severity = "high"
        elif WARNING_RE.search(line):
            severity = "medium"
        if not severity:
            continue
        signature = _signature(line)
        key = (severity, signature.lower())
        if key not in groups:
            groups[key] = {"count": 0, "line": number, "text": line.strip()[:240], "signature": signature}
        groups[key]["count"] = int(groups[key]["count"]) + 1

    issues: List[Issue] = []
    for (severity, _), item in groups.items():
        count = int(item["count"])
        rule = "LOG001" if severity == "high" else "LOG002"
        if not config.rule_enabled(rule):
            continue
        label = "错误/异常" if severity == "high" else "警告"
        message = "日志中发现%s" % label
        if count > 1:
            message += "（同类记录 %d 次）" % count
        issues.append(Issue(
            rule_id=rule, severity=severity, category="logging", message=message,
            path=relative, line=int(item["line"]), column=1,
            suggestion="定位首次出现位置并结合上下文排查根因；修复后确认该模式不再重复。",
            excerpt=str(item["text"]), occurrences=count,
        ))
    return issues, metrics
