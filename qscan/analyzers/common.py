"""Language-neutral and lightweight language-specific checks."""

import re
import io
import tokenize
from pathlib import Path
from typing import List, Tuple

from ..config import Config
from ..models import FileMetrics, Issue


COMMENT_PREFIXES = {
    "Python": ("#",), "Ruby": ("#",), "Shell": ("#",), "PowerShell": ("#",),
    "YAML": ("#",), "TOML": ("#",), "INI": (";", "#"),
    "SQL": ("--",), "HTML": ("<!--",), "XML": ("<!--",),
}

CODE_LANGUAGES = {
    "Python", "JavaScript", "TypeScript", "Java", "Kotlin", "Go", "Rust", "C", "C/C++",
    "C++", "C#", "PHP", "Ruby", "Swift", "Scala", "Shell", "PowerShell", "SQL", "Vue", "Svelte",
    "Dart", "Lua", "R", "Objective-C", "Groovy", "Perl", "Elixir", "Erlang", "Haskell", "Solidity",
}
SECRET_RE = re.compile(
    r"(?i)(api[_-]?key|secret|token|password|passwd|access[_-]?key)\s*[:=]\s*[\"']([^\"']{8,})[\"']"
)
PLACEHOLDER_RE = re.compile(r"(?i)^(example|sample|dummy|test|changeme|your[_-]|xxx|\*+|<.+>)")


def _issue(rule_id: str, severity: str, category: str, message: str, path: str,
           line: int, suggestion: str, excerpt: str = "", column: int = 1) -> Issue:
    return Issue(
        rule_id=rule_id, severity=severity, category=category, message=message,
        path=path, line=line, column=column, suggestion=suggestion,
        excerpt=excerpt.strip()[:240],
    )


def analyze_common(path: Path, relative: str, language: str, text: str,
                   config: Config) -> Tuple[List[Issue], FileMetrics]:
    lines = text.splitlines()
    comment_prefixes = COMMENT_PREFIXES.get(language, ("//", "/*", "*"))
    blank = sum(1 for line in lines if not line.strip())
    comments = sum(1 for line in lines if line.strip().startswith(comment_prefixes))
    metrics = FileMetrics(
        path=relative, language=language, lines=len(lines),
        code_lines=max(0, len(lines) - blank - comments),
        comment_lines=comments, blank_lines=blank,
    )
    issues = _content_issues(relative, language, text, lines, config)
    return issues, metrics


def _python_marker_lines(text: str) -> set:
    python_marker_lines = set()
    try:
        tokens = tokenize.generate_tokens(io.StringIO(text).readline)
        python_marker_lines = {
            token.start[0] for token in tokens
            if token.type == tokenize.COMMENT and re.search(r"\b(TODO|FIXME|HACK|XXX)\b", token.string, re.I)
        }
    except (IndentationError, tokenize.TokenError):
        python_marker_lines = set()
    return python_marker_lines


def _content_issues(relative: str, language: str, text: str, lines: List[str], config: Config) -> List[Issue]:
    issues: List[Issue] = []
    if len(lines) > config.max_file_lines and config.rule_enabled("SIZE001"):
        issues.append(_issue(
            "SIZE001", "medium", "maintainability", "文件过长（%d 行）" % len(lines), relative, 1,
            "按单一职责拆分为更小的模块；建议控制在 %d 行以内。" % config.max_file_lines,
        ))
    python_markers = _python_marker_lines(text) if language == "Python" else set()
    for number, line in enumerate(lines, 1):
        issues.extend(_line_issues(relative, language, line, number, number in python_markers, config))
    if language in CODE_LANGUAGES:
        issues.extend(_language_checks(relative, language, lines, config))
    return issues


def _line_issues(relative: str, language: str, line: str, number: int,
                 python_comment_marker: bool, config: Config) -> List[Issue]:
    issues: List[Issue] = []
    stripped = line.strip()
    if (language in CODE_LANGUAGES and len(line.expandtabs(4)) > config.max_line_length
            and config.rule_enabled("STYLE001")):
        issues.append(_issue(
            "STYLE001", "low", "style", "行长度超过 %d 个字符" % config.max_line_length,
            relative, number, "拆分表达式或提取有意义的局部变量。", stripped,
            config.max_line_length + 1,
        ))
    if line.rstrip(" \t") != line and config.rule_enabled("STYLE002"):
        issues.append(_issue(
            "STYLE002", "info", "style", "行尾存在多余空白", relative, number,
            "删除行尾空白，建议在编辑器中启用自动清理。", stripped,
        ))
    marker_match = re.search(r"\b(TODO|FIXME|HACK|XXX)\b", line, re.IGNORECASE)
    comment_marker = python_comment_marker if language == "Python" else bool(
        marker_match and any(token in line[:marker_match.start()] for token in ("//", "/*", "#", "--"))
    )
    if (language in CODE_LANGUAGES and marker_match and comment_marker and config.rule_enabled("DOC001")):
        issues.append(_issue(
            "DOC001", "info", "maintainability", "发现未完成标记 %s" % marker_match.group(1).upper(),
            relative, number, "关联任务编号并明确处理期限，或完成后删除标记。", stripped,
        ))
    match = SECRET_RE.search(line)
    is_real_secret = match and not PLACEHOLDER_RE.search(match.group(2))
    if is_real_secret and not re.search(r"(?i)(getenv|environ|process\.env)", line):
        if config.rule_enabled("SEC001"):
            issues.append(_issue(
                "SEC001", "critical", "security", "疑似硬编码敏感凭据（%s）" % match.group(1),
                relative, number, "立即轮换该凭据，并改用环境变量或密钥管理服务。", "[敏感内容已隐藏]",
            ))
    return issues


def _language_checks(relative: str, language: str, lines: List[str], config: Config) -> List[Issue]:
    issues: List[Issue] = []
    js_family = {"JavaScript", "TypeScript", "Vue", "Svelte"}
    for number, line in enumerate(lines, 1):
        stripped = line.strip()
        if language in js_family:
            if re.search(r"(^|[^=!])==([^=]|$)|(^|[^!])!=([^=]|$)", line) and config.rule_enabled("JS001"):
                issues.append(_issue(
                    "JS001", "medium", "logic", "使用了宽松相等比较", relative, number,
                    "使用 === 或 !==，避免隐式类型转换。", stripped,
                ))
            if re.search(r"\bvar\s+[A-Za-z_$]", line) and config.rule_enabled("JS002"):
                issues.append(_issue(
                    "JS002", "low", "optimization", "使用了函数作用域变量 var", relative, number,
                    "优先使用 const；确需重新赋值时使用 let。", stripped,
                ))
            if re.search(r"\b(console\.(log|debug)|debugger)\b", line) and config.rule_enabled("DEBUG001"):
                issues.append(_issue(
                    "DEBUG001", "medium", "logging", "存在调试输出或断点语句", relative, number,
                    "移除调试语句，或使用可配置级别的结构化日志。", stripped,
                ))
            if re.search(r"\beval\s*\(", line) and config.rule_enabled("SEC002"):
                issues.append(_issue(
                    "SEC002", "high", "security", "动态执行 eval 可能导致代码注入", relative, number,
                    "使用显式解析器或受限的数据映射替代 eval。", stripped,
                ))
        if language == "SQL" and re.search(r"(?i)\bselect\s+\*\s+from\b", line) and config.rule_enabled("SQL001"):
            issues.append(_issue(
                "SQL001", "low", "optimization", "查询使用 SELECT *", relative, number,
                "只选择业务需要的列，减少数据传输并提高可维护性。", stripped,
            ))
        if language in {"Java", "Kotlin", "C#", "C", "C/C++", "C++", "Go", "Rust"}:
            if re.search(r"\b(printf|System\.out\.print(?:ln)?|Console\.WriteLine)\s*\(", line) and config.rule_enabled("DEBUG001"):
                issues.append(_issue(
                    "DEBUG001", "low", "logging", "发现直接控制台输出", relative, number,
                    "生产代码中使用带级别、上下文和脱敏能力的日志框架。", stripped,
                ))
        if re.search(r"(?i)catch\s*\([^)]*\)\s*\{\s*\}", stripped) and config.rule_enabled("LOGIC004"):
            issues.append(_issue(
                "LOGIC004", "high", "logic", "异常被静默吞掉", relative, number,
                "记录必要上下文并处理异常，无法恢复时继续抛出。", stripped,
            ))
    return issues
