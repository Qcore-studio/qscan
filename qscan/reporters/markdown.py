from pathlib import Path
from typing import List

from ..models import ScanResult


LABELS = {
    "critical": "严重", "high": "高", "medium": "中", "low": "低", "info": "提示",
    "syntax": "语法", "naming": "命名", "logic": "逻辑", "optimization": "优化",
    "logging": "日志", "security": "安全", "maintainability": "可维护性",
    "style": "风格", "complexity": "复杂度", "duplication": "重复代码", "scanner": "扫描器",
}


def _safe(value: object) -> str:
    return str(value).replace("|", "\\|").replace("\n", " ")


def _compact_end(value: object, max_length: int) -> str:
    text = _safe(value)
    if len(text) <= max_length:
        return text
    return text[:max_length - 1].rstrip() + "…"


def _compact_middle(value: object, max_length: int) -> str:
    text = _safe(value)
    if len(text) <= max_length:
        return text
    remaining = max_length - 1
    left = remaining // 2
    right = remaining - left
    return text[:left] + "…" + text[-right:]


def write_markdown(result: ScanResult, path: Path) -> None:
    counts = result.severity_counts()
    rows: List[str] = [
        "# QScan 代码质量报告", "",
        "> 扫描目录：`%s`  " % result.root,
        "> 生成时间：%s  " % result.generated_at,
        "> 综合评分：**%.1f / 100（%s）**" % (result.score, result.grade), "",
        "## 扫描概览", "",
        "| 扫描文件 | 源码文件 | 日志文件 | 总行数 | 问题数 | 耗时 |", "|---:|---:|---:|---:|---:|---:|",
        "| %d | %d | %d | %d | %d | %.3fs |" % (
            result.stats.scanned_files, result.stats.source_files, result.stats.log_files,
            result.stats.total_lines, sum(counts.values()), result.stats.duration_seconds,
        ), "",
        "| 严重 | 高 | 中 | 低 | 提示 |", "|---:|---:|---:|---:|---:|",
        "| %d | %d | %d | %d | %d |" % tuple(counts[key] for key in ("critical", "high", "medium", "low", "info")), "",
        "## 问题明细", "",
    ]
    if not result.issues:
        rows.append("未发现规则覆盖范围内的问题。")
    else:
        rows.extend([
            "> 为保持表格紧凑，过长内容以“…”省略；完整信息请查看同目录下的 `report.html` 或 `report.json`。", "",
            "| 级别 | 规则 | 类别 | 位置 | 问题 | 建议 |",
            "|:---:|:---:|:---:|---|---|---|",
        ])
        for item in result.issues:
            location = "%s:%d:%d" % (item.path, item.line, item.column)
            rows.append("| %s | `%s` | %s | `%s` | %s | %s |" % (
                LABELS.get(item.severity, item.severity), item.rule_id,
                LABELS.get(item.category, item.category), _compact_middle(location, 48),
                _compact_end(item.message, 42), _compact_end(item.suggestion, 42),
            ))
    rows.extend(["", "## 文件质量", "", "| 文件 | 语言 | 行数 | 函数 | 复杂度 | 评分 |", "|---|---|---:|---:|---:|---:|"])
    for item in result.files:
        rows.append("| `%s` | %s | %d | %d | %d | %.1f |" % (
            _compact_middle(item.path, 56), item.language, item.lines, item.functions, item.complexity, item.score,
        ))
    rows.extend(["", "---", "由 QScan %s 生成。报告仅代表内置规则的静态分析结果，关键问题仍需人工复核。" % result.scanner_version, ""])
    path.write_text("\n".join(rows), encoding="utf-8")
