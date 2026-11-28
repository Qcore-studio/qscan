"""AST-backed Python quality checks."""

import ast
import re
from pathlib import Path
from typing import Dict, List, Set

from ..config import Config
from ..models import FileMetrics, Issue


SNAKE_CASE = re.compile(r"^_?[a-z][a-z0-9_]*$")
PASCAL_CASE = re.compile(r"^[A-Z][A-Za-z0-9]*$")


def _excerpt(lines: List[str], line: int) -> str:
    return lines[line - 1].strip()[:240] if 0 < line <= len(lines) else ""


def _new(rule: str, severity: str, category: str, message: str, relative: str,
         node: ast.AST, suggestion: str, lines: List[str]) -> Issue:
    line = getattr(node, "lineno", 1)
    return Issue(
        rule_id=rule, severity=severity, category=category, message=message,
        path=relative, line=line, column=getattr(node, "col_offset", 0) + 1,
        suggestion=suggestion, excerpt=_excerpt(lines, line),
    )


class ComplexityVisitor(ast.NodeVisitor):
    def __init__(self) -> None:
        self.value = 1

    def visit_If(self, node: ast.If) -> None:
        self.value += 1
        self.generic_visit(node)

    def visit_For(self, node: ast.For) -> None:
        self.value += 1
        self.generic_visit(node)

    visit_AsyncFor = visit_For

    def visit_While(self, node: ast.While) -> None:
        self.value += 1
        self.generic_visit(node)

    def visit_IfExp(self, node: ast.IfExp) -> None:
        self.value += 1
        self.generic_visit(node)

    def visit_Try(self, node: ast.Try) -> None:
        self.value += len(node.handlers)
        self.generic_visit(node)

    def visit_BoolOp(self, node: ast.BoolOp) -> None:
        self.value += max(0, len(node.values) - 1)
        self.generic_visit(node)

    def visit_comprehension(self, node: ast.comprehension) -> None:
        self.value += 1 + len(node.ifs)
        self.generic_visit(node)

    def visit_FunctionDef(self, node: ast.FunctionDef) -> None:
        return

    visit_AsyncFunctionDef = visit_FunctionDef
    visit_Lambda = visit_FunctionDef


class PythonAnalyzer(ast.NodeVisitor):
    def __init__(self, relative: str, lines: List[str], config: Config) -> None:
        self.relative = relative
        self.lines = lines
        self.config = config
        self.issues: List[Issue] = []
        self.functions = 0
        self.classes = 0
        self.complexity = 0
        self.imports: Dict[str, ast.AST] = {}
        self.used_names: Set[str] = set()

    def add(self, rule: str, severity: str, category: str, message: str,
            node: ast.AST, suggestion: str) -> None:
        if self.config.rule_enabled(rule):
            self.issues.append(_new(rule, severity, category, message, self.relative, node, suggestion, self.lines))

    def visit_Name(self, node: ast.Name) -> None:
        if isinstance(node.ctx, ast.Load):
            self.used_names.add(node.id)
        self.generic_visit(node)

    def visit_Import(self, node: ast.Import) -> None:
        for alias in node.names:
            self.imports[alias.asname or alias.name.split(".")[0]] = node
        self.generic_visit(node)

    def visit_ImportFrom(self, node: ast.ImportFrom) -> None:
        for alias in node.names:
            if alias.name == "*":
                self.add("PY008", "medium", "maintainability", "使用了通配符导入", node,
                         "显式导入实际使用的名称，避免命名冲突。")
            else:
                self.imports[alias.asname or alias.name] = node
        self.generic_visit(node)

    def visit_ClassDef(self, node: ast.ClassDef) -> None:
        self.classes += 1
        if not PASCAL_CASE.match(node.name):
            self.add("NAME002", "low", "naming", "类名“%s”不符合 PascalCase" % node.name, node,
                     "类名使用大驼峰命名，例如 OrderService。")
        self.generic_visit(node)

    def visit_FunctionDef(self, node: ast.FunctionDef) -> None:
        self._function(node)

    def visit_AsyncFunctionDef(self, node: ast.AsyncFunctionDef) -> None:
        self._function(node)

    def _function(self, node: ast.AST) -> None:
        self.functions += 1
        name = getattr(node, "name", "")
        is_protocol_name = (
            (name.startswith("__") and name.endswith("__"))
            or name.startswith("visit_")
            or name in ("setUp", "tearDown", "setUpClass", "tearDownClass")
        )
        if not is_protocol_name and not SNAKE_CASE.match(name):
            self.add("NAME001", "low", "naming", "函数名“%s”不符合 snake_case" % name, node,
                     "函数和方法使用小写下划线命名，例如 calculate_total。")
        end = getattr(node, "end_lineno", getattr(node, "lineno", 1))
        length = end - getattr(node, "lineno", 1) + 1
        if length > self.config.max_function_lines:
            self.add("SIZE002", "medium", "maintainability", "函数“%s”过长（%d 行）" % (name, length), node,
                     "提取职责明确的辅助函数，减少单个函数承担的工作。")
        args = getattr(node, "args")
        count = len(args.args) + len(args.kwonlyargs)
        if count and args.args and args.args[0].arg in ("self", "cls"):
            count -= 1
        if count > self.config.max_parameters:
            self.add("DESIGN001", "medium", "maintainability", "函数“%s”有 %d 个参数" % (name, count), node,
                     "引入配置对象或拆分职责，降低调用复杂度。")
        defaults = list(args.defaults) + [item for item in args.kw_defaults if item is not None]
        for default in defaults:
            if isinstance(default, (ast.List, ast.Dict, ast.Set)):
                self.add("PY002", "high", "logic", "函数“%s”使用可变默认参数" % name, default,
                         "默认值改为 None，并在函数内部创建新容器。")
        complexity = ComplexityVisitor()
        for statement in getattr(node, "body", []):
            complexity.visit(statement)
        self.complexity += complexity.value
        if complexity.value > self.config.complexity_threshold:
            extreme = max(self.config.complexity_threshold + 10, int(self.config.complexity_threshold * 1.75))
            severity = "high" if complexity.value > extreme else "medium"
            self.add("CPLX001", severity, "complexity", "函数“%s”的圈复杂度为 %d" % (name, complexity.value), node,
                     "使用早返回、拆分条件和提取函数，将复杂度降至 %d 以下。" % self.config.complexity_threshold)
        self._check_unreachable(getattr(node, "body", []))
        self.generic_visit(node)

    def _check_unreachable(self, body: List[ast.stmt]) -> None:
        terminal = False
        for statement in body:
            if terminal:
                self.add("LOGIC002", "high", "logic", "存在永远无法执行的代码", statement,
                         "删除不可达语句，或修正前面的控制流。")
                break
            if isinstance(statement, (ast.Return, ast.Raise, ast.Continue, ast.Break)):
                terminal = True

    def visit_ExceptHandler(self, node: ast.ExceptHandler) -> None:
        if node.type is None:
            self.add("PY003", "high", "logic", "使用了裸 except", node,
                     "只捕获可处理的具体异常类型。")
        elif isinstance(node.type, ast.Name) and node.type.id in ("Exception", "BaseException"):
            self.add("PY004", "medium", "logic", "捕获了过于宽泛的异常 %s" % node.type.id, node,
                     "捕获具体异常；若必须兜底，请记录上下文后重新抛出。")
        if not node.body or all(isinstance(item, ast.Pass) for item in node.body):
            self.add("LOGIC004", "high", "logic", "异常被静默吞掉", node,
                     "记录必要上下文并处理异常，无法恢复时继续抛出。")
        self.generic_visit(node)

    def visit_Call(self, node: ast.Call) -> None:
        name = _call_name(node.func)
        if name in ("eval", "exec", "compile"):
            self.add("SEC002", "high", "security", "动态执行 %s 可能导致代码注入" % name, node,
                     "使用显式解析器或白名单映射替代动态执行。")
        is_cli_module = Path(self.relative).name in ("cli.py", "__main__.py")
        if name == "print" and not is_cli_module:
            self.add("DEBUG001", "low", "logging", "生产代码中存在 print 输出", node,
                     "改用带级别和上下文的 logging 日志。")
        if name in ("subprocess.call", "subprocess.run", "subprocess.Popen", "os.system"):
            for keyword in node.keywords:
                if keyword.arg == "shell" and isinstance(keyword.value, ast.Constant) and keyword.value.value is True:
                    self.add("SEC003", "critical", "security", "子进程启用了 shell=True", node,
                             "以参数数组调用程序，并保持 shell=False；不要拼接外部输入。")
        if name.startswith("requests."):
            for keyword in node.keywords:
                if keyword.arg == "verify" and isinstance(keyword.value, ast.Constant) and keyword.value.value is False:
                    self.add("SEC004", "high", "security", "HTTPS 证书校验被禁用", node,
                             "启用证书校验，必要时配置可信 CA。")
        if name in ("yaml.load", "pickle.loads", "pickle.load"):
            self.add("SEC005", "high", "security", "反序列化不可信数据可能执行任意代码", node,
                     "使用安全加载器或 JSON，并验证输入来源和结构。")
        self.generic_visit(node)

    def visit_Compare(self, node: ast.Compare) -> None:
        values = [node.left] + list(node.comparators)
        if any(isinstance(item, ast.Constant) and item.value is None for item in values):
            if any(isinstance(op, (ast.Eq, ast.NotEq)) for op in node.ops):
                self.add("PY006", "low", "style", "None 使用了 == 或 != 比较", node,
                         "使用 is None 或 is not None。")
        self.generic_visit(node)

    def visit_If(self, node: ast.If) -> None:
        if isinstance(node.test, ast.Constant):
            self.add("LOGIC001", "medium", "logic", "条件判断是固定值 %r" % node.test.value, node,
                     "删除死分支，或修正条件表达式。")
        if node.body and node.orelse and _body_dump(node.body) == _body_dump(node.orelse):
            self.add("LOGIC003", "high", "logic", "if 与 else 分支执行完全相同的代码", node,
                     "检查条件或合并重复分支。")
        self.generic_visit(node)

    def finish(self) -> None:
        if Path(self.relative).name == "__init__.py":
            return
        for name, node in self.imports.items():
            if name not in self.used_names and not name.startswith("_"):
                self.add("PY007", "low", "optimization", "导入“%s”后未使用" % name, node,
                         "删除未使用的导入，减少依赖和加载开销。")


def _call_name(node: ast.AST) -> str:
    if isinstance(node, ast.Name):
        return node.id
    if isinstance(node, ast.Attribute):
        prefix = _call_name(node.value)
        return (prefix + "." if prefix else "") + node.attr
    return ""


def _body_dump(body: List[ast.stmt]) -> str:
    return "|".join(ast.dump(item, annotate_fields=False, include_attributes=False) for item in body)


def analyze_python(path: Path, relative: str, text: str, metrics: FileMetrics,
                   config: Config) -> List[Issue]:
    lines = text.splitlines()
    try:
        tree = ast.parse(text, filename=relative)
    except SyntaxError as exc:
        return [Issue(
            rule_id="SYNTAX001", severity="critical", category="syntax",
            message="Python 语法错误：%s" % (exc.msg or "无法解析"), path=relative,
            line=exc.lineno or 1, column=exc.offset or 1,
            suggestion="根据错误位置修复语法后重新扫描。",
            excerpt=_excerpt(lines, exc.lineno or 1),
        )]
    analyzer = PythonAnalyzer(relative, lines, config)
    analyzer.visit(tree)
    analyzer.finish()
    metrics.functions = analyzer.functions
    metrics.classes = analyzer.classes
    metrics.complexity = analyzer.complexity
    return analyzer.issues
