"""Scan orchestration and project-level analysis."""

from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor, as_completed
import hashlib
import json
import os
from pathlib import Path
import re
import time
from typing import DefaultDict, Dict, List, Optional, Tuple
import xml.etree.ElementTree as ET

from .analyzers.common import analyze_common
from .analyzers.logs import analyze_log
from .analyzers.python import analyze_python
from .config import Config
from .discovery import discover_files, read_text
from .languages import detect_language
from .models import FileMetrics, Issue, SEVERITY_ORDER, ScanResult
from .scoring import calculate_score, grade


class Scanner:
    def __init__(self, root: Path, config: Config, output_dir: Path) -> None:
        self.root = root.resolve()
        self.config = config
        self.output_dir = output_dir.resolve()
        self._source_texts: Dict[str, str] = {}

    def scan(self) -> ScanResult:
        started = time.perf_counter()
        result = ScanResult(root=str(self.root))
        files, skipped = discover_files(self.root, self.config, self.output_dir)
        result.stats.discovered_files = len(files) + skipped
        result.stats.skipped_files = skipped
        workers = self.config.workers or min(32, (os.cpu_count() or 1) + 4)
        scanned: List[Tuple[List[Issue], FileMetrics, Optional[str]]] = []
        if workers == 1:
            scanned = [self._scan_file(path) for path in files]
        else:
            with ThreadPoolExecutor(max_workers=workers) as pool:
                futures = {pool.submit(self._scan_file, path): path for path in files}
                for future in as_completed(futures):
                    scanned.append(future.result())

        for issues, metrics, source_text in scanned:
            result.issues.extend(issues)
            result.files.append(metrics)
            result.stats.scanned_files += 1
            result.stats.total_lines += metrics.lines
            result.stats.code_lines += metrics.code_lines
            if metrics.is_log:
                result.stats.log_files += 1
            else:
                result.stats.source_files += 1
                if source_text is not None:
                    self._source_texts[metrics.path] = source_text

        result.issues.extend(self._find_duplicates())
        result.issues.sort(key=lambda item: (-SEVERITY_ORDER.get(item.severity, 0), item.path, item.line, item.rule_id))
        issues_by_file: DefaultDict[str, List[Issue]] = defaultdict(list)
        for issue in result.issues:
            issues_by_file[issue.path].append(issue)
        for metrics in result.files:
            metrics.score = calculate_score(issues_by_file[metrics.path])
        result.files.sort(key=lambda item: (item.score, item.path.lower()))
        result.score = calculate_score(result.issues)
        result.grade = grade(result.score)
        result.stats.duration_seconds = round(time.perf_counter() - started, 3)
        return result

    def _scan_file(self, path: Path) -> Tuple[List[Issue], FileMetrics, Optional[str]]:
        relative = path.relative_to(self.root).as_posix()
        language = detect_language(path)
        try:
            text = read_text(path)
        except OSError as exc:
            metrics = FileMetrics(path=relative, language=language)
            issue = Issue(
                rule_id="SCAN001", severity="medium", category="scanner",
                message="文件读取失败：%s" % exc, path=relative,
                suggestion="检查文件权限、占用状态和编码。",
            )
            return [issue], metrics, None
        if language == "Log":
            issues, metrics = analyze_log(path, relative, text, self.config)
            return issues, metrics, None
        issues, metrics = analyze_common(path, relative, language, text, self.config)
        if language == "Python":
            issues.extend(analyze_python(path, relative, text, metrics, self.config))
        elif language == "JSON":
            issues.extend(self._check_json(relative, text))
        elif language == "XML":
            issues.extend(self._check_xml(relative, text))
        self._estimate_metrics(language, text, metrics)
        return issues, metrics, text

    def _check_json(self, relative: str, text: str) -> List[Issue]:
        if not self.config.rule_enabled("SYNTAX002"):
            return []
        try:
            json.loads(text)
            return []
        except ValueError as exc:
            return [Issue(
                rule_id="SYNTAX002", severity="critical", category="syntax",
                message="JSON 语法错误：%s" % exc, path=relative,
                line=getattr(exc, "lineno", 1), column=getattr(exc, "colno", 1),
                suggestion="修复缺失的逗号、引号或括号后重新扫描。",
            )]

    def _check_xml(self, relative: str, text: str) -> List[Issue]:
        if not self.config.rule_enabled("SYNTAX003"):
            return []
        try:
            ET.fromstring(text)
            return []
        except ET.ParseError as exc:
            position = getattr(exc, "position", (1, 0))
            return [Issue(
                rule_id="SYNTAX003", severity="critical", category="syntax",
                message="XML 语法错误：%s" % exc, path=relative,
                line=position[0], column=position[1] + 1,
                suggestion="修复未闭合标签、非法字符或错误的嵌套结构。",
            )]

    def _estimate_metrics(self, language: str, text: str, metrics: FileMetrics) -> None:
        if language == "Python":
            return
        analysis_text = _strip_php_non_code(text) if language == "PHP" else text
        patterns = {
            "JavaScript": r"(?:function\s+\w+|(?:const|let|var)\s+\w+\s*=\s*(?:async\s*)?\([^)]*\)\s*=>)",
            "TypeScript": r"(?:function\s+\w+|(?:public|private|protected)?\s*(?:async\s+)?\w+\s*\([^;]*\)\s*[:{])",
            "Java": r"(?:public|private|protected|static|final|synchronized|\s)+[\w<>,?\[\]]+\s+\w+\s*\([^;]*\)\s*\{",
            "C#": r"(?:public|private|protected|internal|static|async|virtual|override|\s)+[\w<>,?\[\]]+\s+\w+\s*\([^;]*\)\s*\{",
            "Go": r"\bfunc\s+(?:\([^)]*\)\s*)?\w+\s*\(",
            "Rust": r"\bfn\s+\w+\s*\(",
            "PHP": r"\bfunction\s+&?\s*[A-Za-z_\x80-\xff][A-Za-z0-9_\x80-\xff]*\s*\(",
        }
        pattern = patterns.get(language)
        if pattern:
            flags = re.MULTILINE | (re.IGNORECASE if language == "PHP" else 0)
            metrics.functions = len(re.findall(pattern, analysis_text, flags))
        if language == "PHP":
            type_pattern = r"\b(?:(?:abstract|final|readonly)\s+)?(?:class|interface|trait|enum)\s+[A-Za-z_\x80-\xff][A-Za-z0-9_\x80-\xff]*"
            metrics.classes = len(re.findall(type_pattern, analysis_text, re.IGNORECASE))
        elif language in {"Java", "Kotlin", "C#", "C++", "TypeScript", "JavaScript"}:
            metrics.classes = len(re.findall(r"\bclass\s+\w+", analysis_text))
        metrics.complexity = len(re.findall(
            r"\b(if|else\s+if|for|while|case|catch)\b|&&|\|\|",
            analysis_text,
            re.IGNORECASE if language == "PHP" else 0,
        )) + metrics.functions

    def _find_duplicates(self) -> List[Issue]:
        size = self.config.duplicate_block_lines
        if size < 3 or not self.config.rule_enabled("DUP001"):
            return []
        occurrences: DefaultDict[str, List[Tuple[str, int, str]]] = defaultdict(list)
        for relative, text in sorted(self._source_texts.items()):
            language = detect_language(Path(relative))
            if language in {"JSON", "YAML", "XML", "TOML", "INI", "Markdown", "Properties"}:
                continue
            normalized: List[Tuple[int, str]] = []
            for number, raw in enumerate(text.splitlines(), 1):
                line = raw.strip()
                if not line or line.startswith(("#", "//", "/*", "*", "--")):
                    continue
                value = re.sub(r"\s+", " ", line)
                normalized.append((number, value))
            for index in range(0, len(normalized) - size + 1):
                block_lines = normalized[index:index + size]
                block = "\n".join(item[1] for item in block_lines)
                if len(block) < self.config.duplicate_min_chars:
                    continue
                digest = hashlib.sha1(block.encode("utf-8", "replace")).hexdigest()
                occurrences[digest].append((relative, block_lines[0][0], block_lines[0][1][:240]))

        issues: List[Issue] = []
        claimed: set = set()
        for places in occurrences.values():
            unique: List[Tuple[str, int, str]] = []
            for place in places:
                key = (place[0], place[1])
                if key not in claimed and all(not (p[0] == place[0] and abs(p[1] - place[1]) < size) for p in unique):
                    unique.append(place)
            if len(unique) < 2:
                continue
            first = unique[0]
            for duplicate in unique[1:]:
                claimed.add((duplicate[0], duplicate[1]))
                issues.append(Issue(
                    rule_id="DUP001", severity="medium", category="duplication",
                    message="发现至少 %d 行重复代码；原始位置：%s:%d" % (size, first[0], first[1]),
                    path=duplicate[0], line=duplicate[1], column=1,
                    suggestion="提取公共函数、组件或模块，并用清晰的接口复用。",
                    excerpt=duplicate[2], occurrences=len(unique) - 1,
                ))
                break
            if len(issues) >= 100:
                break
        return issues


def scan_directory(root: Path, config: Config, output_dir: Path) -> ScanResult:
    if not root.exists():
        raise ValueError("扫描目录不存在：%s" % root)
    if not root.is_dir():
        raise ValueError("扫描目标不是目录：%s" % root)
    return Scanner(root, config, output_dir).scan()


def _strip_php_non_code(text: str) -> str:
    """Blank PHP comments and string contents while preserving line structure."""
    pattern = re.compile(
        r"/\*.*?\*/|//[^\r\n]*|\#(?!\[)[^\r\n]*|'(?:\\.|[^'\\])*'|\"(?:\\.|[^\"\\])*\"",
        re.DOTALL,
    )

    def replace(match: re.Match) -> str:
        value = match.group(0)
        return "\n" * value.count("\n") if "\n" in value else " "

    return pattern.sub(replace, text)
