# QScan — Local Code Quality Scanner

[![CI](https://github.com/Qcore-studio/qscan/actions/workflows/ci.yml/badge.svg)](https://github.com/Qcore-studio/qscan/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)
[![Python 3.8+](https://img.shields.io/badge/python-3.8%2B-blue.svg)](https://www.python.org)

[中文文档](README.zh.md)

QScan is a **zero-dependency, fully local** code quality scanner. Point it at a directory and it recursively reads every recognizable text file, then produces a quality report covering syntax, naming, logic, security, complexity, maintainability, duplicate code, optimization hints, and runtime logs. Binary files, oversized files, third-party dependencies, and build artifacts are safely skipped.

**Your source code never leaves your machine.** Nothing is uploaded. Works on Windows, macOS, and Linux with Python 3.8+.

Reports are generated in Chinese by default (English report support is on the roadmap).

## Example Report

A real scan of [records](https://github.com/kennethreitz/records), a popular Python library — score, risk distribution, and per-file quality at a glance:

![QScan report scanning the records project](docs/screenshot-records.png)

## Quick Start

No installation required — run it from the project directory:

```bash
python -m qscan /path/to/your-project
```

On Windows you can also double-click `scan.bat`, type a directory (or drag one onto the file), and the HTML report opens automatically when the scan finishes. Keep `scan.bat` and `scan.ps1` together.

Reports are written to `.qscan-report` inside the scanned directory by default:

- `report.html` — searchable, filterable visual report (recommended)
- `report.md` — compact tables for code review or wikis
- `report.json` — structured data for CI, dashboards, or further processing

Or install it as a system command:

```bash
python -m pip install -e .
qscan scan /path/to/your-project
```

## Common Commands

```bash
# Scan the current directory
python -m qscan .

# Custom output directory, single report format
python -m qscan scan . -o artifacts/quality --format html

# Generate a tunable default config
python -m qscan init

# Exit with code 1 if any "high" or "critical" issue is found (CI gate)
python -m qscan scan . --fail-on high

# Limit concurrency on large repos
python -m qscan scan . --workers 4
```

## What It Checks

| Dimension | Representative checks |
|---|---|
| Syntax | Python AST parsing, JSON/XML validation |
| Naming | snake_case functions, PascalCase classes (Python) |
| Logic | constant conditions, identical if/else branches, unreachable code, swallowed exceptions, mutable default arguments |
| Complexity | cyclomatic complexity, overlong functions, oversized files, too many parameters |
| Optimization | unused imports, `var`, `SELECT *`, cross-file duplicate blocks |
| Security | hardcoded credentials, dynamic execution, `shell=True`, disabled TLS verification, unsafe deserialization |
| Logs | ERROR/FATAL/Exception/Traceback and WARN/timeout/deprecated detection, normalized aggregation of repeated messages |
| Style | overlong lines, trailing whitespace, TODO/FIXME, debug output |

Recognizes 30 languages including Python, JavaScript, TypeScript, Java, Kotlin, Go, Rust, C/C++, C#, PHP, Ruby, Swift, Scala, Dart, Lua, R, Objective-C, Groovy, Perl, Elixir, Erlang, Haskell, Solidity, Shell, PowerShell, SQL, Vue, Svelte, and HTML/CSS, plus common config and log files. Unknown text extensions still get generic checks. Python receives deep AST analysis; other languages get generic and targeted lightweight rules.

## Configuration

`python -m qscan init` generates `.qscan.json`:

```json
{
  "excludes": [".git", "node_modules", "dist", "build", ".venv", "runtime/cache", "*.min.js"],
  "max_file_size_kb": 2048,
  "max_line_length": 120,
  "max_function_lines": 80,
  "max_file_lines": 800,
  "max_parameters": 6,
  "complexity_threshold": 15,
  "duplicate_block_lines": 6,
  "duplicate_min_chars": 100,
  "workers": 0,
  "enabled_rules": [],
  "disabled_rules": []
}
```

`workers: 0` auto-selects concurrency. A non-empty `enabled_rules` acts as an allowlist; `disabled_rules` silences noisy or irrelevant rules, e.g.:

```json
{ "disabled_rules": ["STYLE001", "DOC001", "DEBUG001"] }
```

## CI Example (GitHub Actions)

```yaml
- name: Code quality scan
  run: python -m qscan scan . -o artifacts/qscan --fail-on high
- name: Upload report
  uses: actions/upload-artifact@v4
  if: always()
  with:
    name: qscan-report
    path: artifacts/qscan
```

## Scoring

Every project starts at 100; issues deduct points by severity — critical issues cost the most, hints the least. Repeated log messages increase impact but are capped so a single spamming exception cannot distort the report. The score is for quick comparison and trend tracking; it does not replace human code review, compilers, language-specific linters, or security audits.

## Development & Tests

```bash
python -m unittest discover -s tests -v
```

## License

MIT