# QScan — 本地代码质量扫描助手

[![CI](https://github.com/Qcore-studio/qscan/actions/workflows/ci.yml/badge.svg)](https://github.com/Qcore-studio/qscan/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)
[![Python 3.8+](https://img.shields.io/badge/python-3.8%2B-blue.svg)](https://www.python.org)

[English](README.md)

QScan 是一款**零外部依赖、完全本地运行**的代码质量扫描工具。给它一个代码目录，它会递归读取其中所有可识别的文本文件，从语法、命名、逻辑、安全、复杂度、可维护性、重复代码、可优化代码与运行日志等维度生成质量报告。二进制文件、超大文件、第三方依赖与构建产物会安全跳过。

**你的源代码永远不离开本机。** 没有任何上传行为。支持 Windows、macOS 与 Linux，运行环境为 Python 3.8 或更高版本。

报告默认以中文生成（英文报告支持已在路线图中）。

## 报告示例

对知名 Python 库 [records](https://github.com/kennethreitz/records) 的真实扫描——评分、风险分布、逐文件质量一目了然：

![QScan 扫描 records 项目的报告](docs/screenshot-records.png)

## 快速开始

无需安装即可在项目目录运行：

```bash
python -m qscan /path/to/your-project
```

Windows 用户也可以双击 `scan.bat` 后输入代码目录，或把目录拖到该文件上；扫描完成后会自动打开 HTML 报告。`scan.bat` 会调用同目录下的 `scan.ps1`，请保持两个文件放在一起。

报告默认写入待扫描目录的 `.qscan-report`：

- `report.html`：可搜索、可筛选的可视化报告（推荐查看）
- `report.md`：紧凑表格，方便在代码评审或知识库中阅读
- `report.json`：供 CI、平台或二次开发消费的结构化数据

也可以安装成系统命令：

```bash
python -m pip install -e .
qscan scan /path/to/your-project
```

## 常用命令

```bash
# 扫描当前目录
python -m qscan .

# 指定输出目录和单一报告格式
python -m qscan scan . -o artifacts/quality --format html

# 生成可调整的默认配置
python -m qscan init

# 发现"高风险"或"严重"问题时以状态码 1 退出（CI 门禁）
python -m qscan scan . --fail-on high

# 大型仓库限制并发数量
python -m qscan scan . --workers 4
```

## 检测范围

| 维度 | 代表性能力 |
|---|---|
| 语法规范 | Python AST 解析，JSON/XML 语法校验 |
| 命名规范 | Python 函数 snake_case、类 PascalCase |
| 代码逻辑 | 固定条件、相同 if/else 分支、不可达代码、异常吞噬、可变默认参数 |
| 复杂度 | 函数圈复杂度、超长函数、超大文件、参数过多 |
| 优化建议 | 未使用导入、`var`、`SELECT *`、跨文件重复代码块 |
| 安全风险 | 硬编码凭据、动态执行、`shell=True`、关闭 TLS 校验、危险反序列化 |
| 日志质量 | ERROR/FATAL/Exception/Traceback 与 WARN/timeout/deprecated 识别，同类消息归一聚合 |
| 通用风格 | 超长行、尾随空格、TODO/FIXME、调试输出 |

支持识别 30 种语言，包括 Python、JavaScript、TypeScript、Java、Kotlin、Go、Rust、C/C++、C#、PHP、Ruby、Swift、Scala、Dart、Lua、R、Objective-C、Groovy、Perl、Elixir、Erlang、Haskell、Solidity、Shell、PowerShell、SQL、Vue、Svelte 与 HTML/CSS，以及常见配置文件和日志文件。未知扩展名的文本文件也会接受通用检查。Python 提供 AST 深度分析，其他语言提供通用与针对性轻量规则。

## 配置

运行 `python -m qscan init` 会生成 `.qscan.json`：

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

`workers` 为 `0` 时自动选择并发数。`enabled_rules` 非空时只启用列出的规则；`disabled_rules` 可关闭误报较多或不适合当前项目的规则，例如：

```json
{ "disabled_rules": ["STYLE001", "DOC001", "DEBUG001"] }
```

## CI 示例（GitHub Actions）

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

## 评分说明

每个项目从 100 分开始，按问题级别扣分：严重问题影响最大，提示类问题影响最小。重复日志会提高影响，但设置了上限，避免单一异常刷屏让报告失真。评分用于快速比较和趋势观察，不替代人工代码评审、编译器、专业语言 Linter 或安全审计。

## 开发与测试

```bash
python -m unittest discover -s tests -v
```

## 许可证

MIT