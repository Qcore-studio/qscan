"""QScan command-line interface."""

import argparse
from pathlib import Path
import sys
from typing import List, Optional

from . import __version__
from .config import load_config, write_default_config
from .engine import scan_directory
from .models import SEVERITY_ORDER
from .reporters import write_html, write_json, write_markdown


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="qscan",
        description="扫描源代码与日志，生成代码质量报告。",
    )
    parser.add_argument("--version", action="version", version="QScan %s" % __version__)
    sub = parser.add_subparsers(dest="command")
    scan = sub.add_parser("scan", help="扫描一个代码目录")
    scan.add_argument("path", nargs="?", default=".", help="待扫描目录（默认：当前目录）")
    scan.add_argument("-o", "--output", help="报告输出目录（默认：扫描目录/.qscan-report）")
    scan.add_argument("--format", choices=("all", "html", "json", "markdown"), default="all", help="报告格式")
    scan.add_argument("--config", help="JSON 配置文件路径（默认读取扫描目录/.qscan.json）")
    scan.add_argument("--workers", type=int, help="并发文件数；1 表示串行")
    scan.add_argument(
        "--fail-on", choices=("none", "critical", "high", "medium", "low", "info"), default="none",
        help="发现指定或更高级别问题时返回失败状态，适用于 CI",
    )
    scan.add_argument("--quiet", action="store_true", help="仅输出报告路径或错误")
    init = sub.add_parser("init", help="在当前目录生成默认配置")
    init.add_argument("path", nargs="?", default=".qscan.json", help="配置文件路径")
    init.add_argument("--force", action="store_true", help="覆盖已有配置")
    return parser


def _normalize_argv(argv: List[str]) -> List[str]:
    if not argv:
        return ["scan", "."]
    first = argv[0]
    if first not in ("scan", "init", "-h", "--help", "--version"):
        return ["scan"] + argv
    return argv


def _run_scan(args: argparse.Namespace) -> int:
    root = Path(args.path).expanduser().resolve()
    output = Path(args.output).expanduser().resolve() if args.output else root / ".qscan-report"
    try:
        config = load_config(root, args.config)
        if args.workers is not None:
            if args.workers < 1:
                raise ValueError("--workers 必须大于 0")
            config.workers = args.workers
        output.mkdir(parents=True, exist_ok=True)
        result = scan_directory(root, config, output)
        written: List[Path] = []
        if args.format in ("all", "html"):
            target = output / "report.html"
            write_html(result, target)
            written.append(target)
        if args.format in ("all", "json"):
            target = output / "report.json"
            write_json(result, target)
            written.append(target)
        if args.format in ("all", "markdown"):
            target = output / "report.md"
            write_markdown(result, target)
            written.append(target)
    except (OSError, ValueError) as exc:
        print("QScan 错误：%s" % exc, file=sys.stderr)
        return 2

    counts = result.severity_counts()
    if not args.quiet:
        print("QScan 扫描完成")
        print("  目录：%s" % root)
        print("  文件：%d（源码 %d，日志 %d）" % (
            result.stats.scanned_files, result.stats.source_files, result.stats.log_files,
        ))
        print("  问题：%d（严重 %d / 高 %d / 中 %d / 低 %d / 提示 %d）" % (
            sum(counts.values()), counts["critical"], counts["high"], counts["medium"],
            counts["low"], counts["info"],
        ))
        print("  评分：%.1f / 100（%s）" % (result.score, result.grade))
        print("  耗时：%.3f 秒" % result.stats.duration_seconds)
    for path in written:
        print("  报告：%s" % path)

    if args.fail_on != "none":
        threshold = SEVERITY_ORDER[args.fail_on]
        if any(SEVERITY_ORDER.get(issue.severity, 0) >= threshold for issue in result.issues):
            return 1
    return 0


def _run_init(args: argparse.Namespace) -> int:
    path = Path(args.path).expanduser().resolve()
    if path.exists() and not args.force:
        print("QScan 错误：配置已存在；如需覆盖请使用 --force：%s" % path, file=sys.stderr)
        return 2
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        write_default_config(path)
    except OSError as exc:
        print("QScan 错误：%s" % exc, file=sys.stderr)
        return 2
    print("已生成配置：%s" % path)
    return 0


def main(argv: Optional[List[str]] = None) -> int:
    raw = list(sys.argv[1:] if argv is None else argv)
    args = _parser().parse_args(_normalize_argv(raw))
    if args.command == "init":
        return _run_init(args)
    if args.command == "scan":
        return _run_scan(args)
    _parser().print_help()
    return 0

