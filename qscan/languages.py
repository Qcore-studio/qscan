"""Language detection by file name and extension."""

from pathlib import Path
from typing import Dict


EXTENSIONS: Dict[str, str] = {
    ".py": "Python", ".pyw": "Python",
    ".js": "JavaScript", ".jsx": "JavaScript",
    ".ts": "TypeScript", ".tsx": "TypeScript",
    ".java": "Java", ".kt": "Kotlin", ".kts": "Kotlin",
    ".go": "Go", ".rs": "Rust",
    ".c": "C", ".h": "C/C++", ".cc": "C++", ".cpp": "C++", ".cxx": "C++", ".hpp": "C++",
    ".cs": "C#", ".php": "PHP", ".rb": "Ruby", ".swift": "Swift",
    ".scala": "Scala", ".sh": "Shell", ".bash": "Shell", ".ps1": "PowerShell",
    ".dart": "Dart", ".lua": "Lua", ".r": "R", ".m": "Objective-C", ".mm": "Objective-C",
    ".groovy": "Groovy", ".pl": "Perl", ".pm": "Perl", ".ex": "Elixir", ".exs": "Elixir",
    ".erl": "Erlang", ".hrl": "Erlang", ".hs": "Haskell", ".sol": "Solidity",
    ".sql": "SQL", ".vue": "Vue", ".svelte": "Svelte",
    ".html": "HTML", ".htm": "HTML", ".css": "CSS", ".scss": "SCSS", ".less": "Less",
    ".json": "JSON", ".yaml": "YAML", ".yml": "YAML", ".xml": "XML",
    ".toml": "TOML", ".ini": "INI", ".properties": "Properties",
    ".md": "Markdown",
    ".txt": "Text",
}

LOG_EXTENSIONS = {".log", ".out", ".err", ".trace"}
SPECIAL_NAMES = {
    "dockerfile": "Dockerfile", "makefile": "Makefile", "jenkinsfile": "Jenkinsfile",
    "gemfile": "Ruby", "rakefile": "Ruby",
}


def detect_language(path: Path) -> str:
    name = path.name.lower()
    if name in SPECIAL_NAMES:
        return SPECIAL_NAMES[name]
    if (path.suffix.lower() in LOG_EXTENSIONS or ".log." in name
            or name.endswith((".log.txt", ".error.log"))
            or (path.suffix.lower() == ".txt" and any(word in name for word in ("log", "error", "trace")))):
        return "Log"
    # Unknown extensions are still scanned as text after binary detection.
    return EXTENSIONS.get(path.suffix.lower(), "Text")


def is_supported(path: Path) -> bool:
    return bool(detect_language(path))
