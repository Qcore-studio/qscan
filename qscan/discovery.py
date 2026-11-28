"""Safe recursive file discovery."""

import fnmatch
import os
from pathlib import Path
from typing import List, Tuple

from .config import Config
from .languages import detect_language


def _matches(path: Path, relative: str, patterns: List[str]) -> bool:
    parts = path.parts
    normalized = relative.replace("\\", "/")
    for pattern in patterns:
        clean = pattern.replace("\\", "/").strip("/")
        if not clean:
            continue
        if fnmatch.fnmatch(normalized, clean) or fnmatch.fnmatch(path.name, clean):
            return True
        if "/" not in clean and any(fnmatch.fnmatch(part, clean) for part in parts):
            return True
        if normalized.startswith(clean + "/"):
            return True
    return False


def discover_files(root: Path, config: Config, output_dir: Path) -> Tuple[List[Path], int]:
    files: List[Path] = []
    skipped = 0
    output_abs = output_dir.resolve()
    for current, dirs, names in os.walk(str(root), followlinks=False):
        current_path = Path(current)
        kept_dirs = []
        for dirname in dirs:
            candidate = current_path / dirname
            try:
                if candidate.is_symlink() or candidate.resolve() == output_abs:
                    skipped += 1
                    continue
            except OSError:
                skipped += 1
                continue
            rel = str(candidate.relative_to(root))
            if _matches(candidate, rel, config.excludes):
                skipped += 1
            else:
                kept_dirs.append(dirname)
        dirs[:] = kept_dirs
        for name in names:
            path = current_path / name
            rel = str(path.relative_to(root))
            if _matches(path, rel, config.excludes):
                skipped += 1
                continue
            try:
                if path.is_symlink() or path.stat().st_size > config.max_file_size_kb * 1024:
                    skipped += 1
                    continue
                with path.open("rb") as stream:
                    sample = stream.read(4096)
                    control_bytes = sum(1 for byte in sample if byte < 9 or 13 < byte < 32)
                    utf16_bom = sample.startswith((b"\xff\xfe", b"\xfe\xff"))
                    if (not utf16_bom and b"\x00" in sample) or (sample and not utf16_bom and control_bytes / len(sample) > 0.15):
                        skipped += 1
                        continue
            except OSError:
                skipped += 1
                continue
            files.append(path)
    files.sort(key=lambda item: str(item).lower())
    return files, skipped


def read_text(path: Path) -> str:
    data = path.read_bytes()
    for encoding in ("utf-8-sig", "utf-8", "utf-16", "gb18030", "latin-1"):
        try:
            return data.decode(encoding)
        except UnicodeDecodeError:
            continue
    return data.decode("utf-8", "replace")
