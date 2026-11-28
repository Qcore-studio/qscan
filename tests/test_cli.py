from pathlib import Path
import tempfile
import unittest

from qscan.cli import main


class CliTests(unittest.TestCase):
    def test_scan_writes_all_formats(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "app.py").write_text("value = 1\n", encoding="utf-8")
            code = main(["scan", str(root), "--quiet"])
            self.assertEqual(code, 0)
            self.assertTrue((root / ".qscan-report" / "report.html").exists())
            self.assertTrue((root / ".qscan-report" / "report.json").exists())
            self.assertTrue((root / ".qscan-report" / "report.md").exists())

    def test_fail_on_threshold(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "broken.json").write_text("{", encoding="utf-8")
            code = main(["scan", str(root), "--quiet", "--fail-on", "high"])
            self.assertEqual(code, 1)


if __name__ == "__main__":
    unittest.main()
