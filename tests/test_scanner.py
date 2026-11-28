import json
from pathlib import Path
import tempfile
import unittest

from qscan.config import Config, load_config
from qscan.engine import scan_directory
from qscan.models import Issue
from qscan.reporters import write_html, write_json, write_markdown


class ScannerTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.output = self.root / ".qscan-report"

    def tearDown(self):
        self.temp.cleanup()

    def scan(self, config=None):
        return scan_directory(self.root, config or Config(), self.output)

    def test_python_ast_rules_and_metrics(self):
        (self.root / "bad.py").write_text(
            "import os\n\n"
            "def BadName(items=[]):\n"
            "    if True:\n"
            "        print('debug')\n"
            "    try:\n"
            "        return len(items)\n"
            "        print('never')\n"
            "    except:\n"
            "        pass\n",
            encoding="utf-8",
        )
        result = self.scan()
        rule_ids = {item.rule_id for item in result.issues}
        self.assertTrue({"NAME001", "PY002", "LOGIC001", "DEBUG001", "PY003", "LOGIC004", "PY007"}.issubset(rule_ids))
        self.assertEqual(result.stats.source_files, 1)
        self.assertEqual(result.files[0].functions, 1)
        self.assertLess(result.score, 100)

    def test_syntax_and_log_aggregation(self):
        (self.root / "broken.json").write_text('{"ok": true,}', encoding="utf-8")
        (self.root / "service.log").write_text(
            "2026-01-01 10:00:00 ERROR request 123 failed\n"
            "2026-01-01 10:00:01 ERROR request 456 failed\n"
            "2026-01-01 10:00:02 WARN retry 1\n",
            encoding="utf-8",
        )
        result = self.scan()
        json_issue = next(item for item in result.issues if item.rule_id == "SYNTAX002")
        log_error = next(item for item in result.issues if item.rule_id == "LOG001")
        self.assertEqual(json_issue.severity, "critical")
        self.assertEqual(log_error.occurrences, 2)
        self.assertEqual(result.stats.log_files, 1)

    def test_duplicate_detection(self):
        block = "".join("value_%d = calculate_something_really_long(%d)\n" % (i, i) for i in range(7))
        (self.root / "one.py").write_text(block, encoding="utf-8")
        (self.root / "two.py").write_text(block, encoding="utf-8")
        result = self.scan(Config(duplicate_block_lines=6, duplicate_min_chars=100))
        duplicate = [item for item in result.issues if item.rule_id == "DUP001"]
        self.assertTrue(duplicate)
        self.assertIn("one.py", duplicate[0].message)

    def test_config_can_disable_rules(self):
        (self.root / ".qscan.json").write_text(
            json.dumps({"disabled_rules": ["DEBUG001"]}), encoding="utf-8"
        )
        (self.root / "app.py").write_text("print('hello')\n", encoding="utf-8")
        result = self.scan(load_config(self.root))
        self.assertNotIn("DEBUG001", {item.rule_id for item in result.issues})

    def test_reports_are_created_and_escaped(self):
        (self.root / "a.py").write_text("# TODO <script>alert(1)</script>\n", encoding="utf-8")
        result = self.scan()
        long_path = "runtime/cache/" + ("a" * 90) + ".php"
        result.issues.append(Issue(
            rule_id="DUP001", severity="medium", category="duplication",
            message="发现重复代码，原始位置：" + long_path, path=long_path,
            suggestion="提取公共函数并复用。",
        ))
        self.output.mkdir()
        html_path = self.output / "report.html"
        json_path = self.output / "report.json"
        md_path = self.output / "report.md"
        write_html(result, html_path)
        write_json(result, json_path)
        write_markdown(result, md_path)
        self.assertIn("&lt;script&gt;", html_path.read_text(encoding="utf-8"))
        self.assertEqual(json.loads(json_path.read_text(encoding="utf-8"))["schema_version"], "1.0")
        markdown = md_path.read_text(encoding="utf-8")
        self.assertIn("QScan 代码质量报告", markdown)
        self.assertIn("…", markdown)
        self.assertNotIn(long_path, markdown)
        self.assertIn(long_path, json_path.read_text(encoding="utf-8"))

    def test_generated_cache_is_excluded_but_logs_are_scanned(self):
        cache = self.root / "runtime" / "cache"
        logs = self.root / "runtime" / "logs"
        cache.mkdir(parents=True)
        logs.mkdir(parents=True)
        secret_key = "to" + "ken"
        generated_secret = secret_key + " = 'generated-secret-value'\n"
        (cache / "generated.php").write_text(generated_secret, encoding="utf-8")
        (logs / "app.log").write_text("ERROR request failed\n", encoding="utf-8")
        result = self.scan()
        self.assertEqual(result.stats.scanned_files, 1)
        self.assertEqual(result.files[0].path, "runtime/logs/app.log")

    def test_php_named_functions_and_classes_are_counted(self):
        (self.root / "AuthController.php").write_text(
            "<?php\n"
            "// function ignoredComment() {}\n"
            "final class AuthController {\n"
            "    #[Route] public function index(): void {}\n"
            "    protected static function &token(): string { return 'function ignoredString()'; }\n"
            "    public function callback(): void { $fn = function ($value) { return $value; }; }\n"
            "}\n",
            encoding="utf-8",
        )
        result = self.scan()
        metrics = result.files[0]
        self.assertEqual(metrics.language, "PHP")
        self.assertEqual(metrics.functions, 3)
        self.assertEqual(metrics.classes, 1)
        self.assertGreaterEqual(metrics.complexity, 3)

    def test_unknown_text_extension_is_scanned(self):
        secret_key = "pass" + "word"
        credential = secret_key + " = " + repr("s3cret-" + "production-value") + "\n"
        (self.root / "custom.code").write_text(credential, encoding="utf-8")
        result = self.scan()
        self.assertEqual(result.stats.scanned_files, 1)
        self.assertEqual(result.files[0].language, "Text")
        self.assertIn("SEC001", {item.rule_id for item in result.issues})

    def test_unsupported_and_excluded_files_are_skipped(self):
        (self.root / "image.bin").write_bytes(b"\x00\x01")
        vendor = self.root / "node_modules"
        vendor.mkdir()
        (vendor / "bad.js").write_text("eval('x')", encoding="utf-8")
        (self.root / "ok.py").write_text("value = 1\n", encoding="utf-8")
        result = self.scan()
        self.assertEqual(result.stats.scanned_files, 1)
        self.assertEqual(result.files[0].path, "ok.py")


if __name__ == "__main__":
    unittest.main()
