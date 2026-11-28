"""Data models shared by scanners and reporters."""

from dataclasses import asdict, dataclass, field
from datetime import datetime
import hashlib
from typing import Any, Dict, List, Optional


SEVERITY_ORDER = {"critical": 5, "high": 4, "medium": 3, "low": 2, "info": 1}


@dataclass
class Issue:
    rule_id: str
    severity: str
    category: str
    message: str
    path: str
    line: int = 1
    column: int = 1
    suggestion: str = ""
    excerpt: str = ""
    occurrences: int = 1
    fingerprint: str = ""

    def __post_init__(self) -> None:
        if not self.fingerprint:
            raw = "%s|%s|%s|%s" % (self.rule_id, self.path, self.line, self.message)
            self.fingerprint = hashlib.sha1(raw.encode("utf-8", "replace")).hexdigest()[:16]

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class FileMetrics:
    path: str
    language: str
    lines: int = 0
    code_lines: int = 0
    comment_lines: int = 0
    blank_lines: int = 0
    functions: int = 0
    classes: int = 0
    complexity: int = 0
    score: float = 100.0
    is_log: bool = False

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class ScanStats:
    discovered_files: int = 0
    scanned_files: int = 0
    skipped_files: int = 0
    source_files: int = 0
    log_files: int = 0
    total_lines: int = 0
    code_lines: int = 0
    duration_seconds: float = 0.0

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class ScanResult:
    root: str
    issues: List[Issue] = field(default_factory=list)
    files: List[FileMetrics] = field(default_factory=list)
    stats: ScanStats = field(default_factory=ScanStats)
    score: float = 100.0
    grade: str = "A"
    generated_at: str = field(default_factory=lambda: datetime.now().astimezone().isoformat(timespec="seconds"))
    scanner_version: str = "1.0.0"
    error: Optional[str] = None

    def severity_counts(self) -> Dict[str, int]:
        counts = {key: 0 for key in SEVERITY_ORDER}
        for issue in self.issues:
            counts[issue.severity] = counts.get(issue.severity, 0) + issue.occurrences
        return counts

    def category_counts(self) -> Dict[str, int]:
        counts: Dict[str, int] = {}
        for issue in self.issues:
            counts[issue.category] = counts.get(issue.category, 0) + issue.occurrences
        return dict(sorted(counts.items(), key=lambda item: (-item[1], item[0])))

    def to_dict(self) -> Dict[str, Any]:
        return {
            "schema_version": "1.0",
            "scanner_version": self.scanner_version,
            "generated_at": self.generated_at,
            "root": self.root,
            "score": self.score,
            "grade": self.grade,
            "summary": {
                "severity": self.severity_counts(),
                "category": self.category_counts(),
            },
            "stats": self.stats.to_dict(),
            "files": [item.to_dict() for item in self.files],
            "issues": [item.to_dict() for item in self.issues],
            "error": self.error,
        }

