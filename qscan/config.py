"""Configuration loading and validation."""

from dataclasses import asdict, dataclass, field
import json
from pathlib import Path
from typing import Any, Dict, List, Optional


DEFAULT_EXCLUDES = [
    ".git", ".svn", ".hg", ".idea", ".vscode", ".qscan-report",
    "node_modules", "vendor", "dist", "build", "target", "coverage",
    ".venv", "venv", "env", "__pycache__", ".pytest_cache", ".mypy_cache",
    "runtime/cache", "storage/framework/cache", "storage/framework/views", "bootstrap/cache",
    "*.min.js", "*.min.css", "*.map", "package-lock.json", "yarn.lock",
    "pnpm-lock.yaml", "poetry.lock", "Pipfile.lock",
]


@dataclass
class Config:
    excludes: List[str] = field(default_factory=lambda: list(DEFAULT_EXCLUDES))
    max_file_size_kb: int = 2048
    max_line_length: int = 120
    max_function_lines: int = 80
    max_file_lines: int = 800
    max_parameters: int = 6
    complexity_threshold: int = 15
    duplicate_block_lines: int = 6
    duplicate_min_chars: int = 100
    workers: int = 0
    enabled_rules: List[str] = field(default_factory=list)
    disabled_rules: List[str] = field(default_factory=list)

    def rule_enabled(self, rule_id: str) -> bool:
        if rule_id in self.disabled_rules:
            return False
        return not self.enabled_rules or rule_id in self.enabled_rules

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


def load_config(root: Path, explicit_path: Optional[str] = None) -> Config:
    path = Path(explicit_path).expanduser() if explicit_path else root / ".qscan.json"
    config = Config()
    if not path.exists():
        return config
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise ValueError("无法读取配置文件 %s: %s" % (path, exc))
    if not isinstance(raw, dict):
        raise ValueError("配置文件顶层必须是 JSON 对象")
    valid = set(config.to_dict())
    unknown = set(raw) - valid
    if unknown:
        raise ValueError("未知配置项: %s" % ", ".join(sorted(unknown)))
    for key, value in raw.items():
        setattr(config, key, value)
    _validate(config)
    return config


def _validate(config: Config) -> None:
    numeric = [
        "max_file_size_kb", "max_line_length", "max_function_lines",
        "max_file_lines", "max_parameters", "complexity_threshold",
        "duplicate_block_lines", "duplicate_min_chars", "workers",
    ]
    for name in numeric:
        value = getattr(config, name)
        if not isinstance(value, int) or value < 0:
            raise ValueError("%s 必须是非负整数" % name)
    for name in ("excludes", "enabled_rules", "disabled_rules"):
        if not isinstance(getattr(config, name), list):
            raise ValueError("%s 必须是数组" % name)


def write_default_config(path: Path) -> None:
    path.write_text(
        json.dumps(Config().to_dict(), ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
