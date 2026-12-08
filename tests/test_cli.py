"""CLI 与策略自检测试（含退出码契约）。"""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from tools.validator.cli import EXIT_ACCEPT, EXIT_REJECT, EXIT_USAGE, main, self_check

REPO_ROOT = Path(__file__).resolve().parent.parent


class TestSelfCheckOnRealPolicy(unittest.TestCase):
    def test_repository_policy_is_self_consistent(self):
        report = self_check(REPO_ROOT)
        self.assertEqual(report.decision, "ACCEPT", report.as_dict())

    def test_cli_self_check_exit_zero(self):
        self.assertEqual(main(["--self-check", "--repo-root", str(REPO_ROOT)]), EXIT_ACCEPT)


class TestCliEndToEnd(unittest.TestCase):
    def _write(self, data: dict) -> Path:
        fh = tempfile.NamedTemporaryFile(
            "w", suffix=".json", delete=False, encoding="utf-8"
        )
        json.dump(data, fh, ensure_ascii=False)
        fh.close()
        self.addCleanup(lambda: Path(fh.name).unlink(missing_ok=True))
        return Path(fh.name)

    def test_accepts_owner_change(self):
        payload = {
            "schema_version": 1,
            "repository": {
                "id": 1488552932,
                "node_id": "R_kgDOWLmD5A",
                "owner": {"id": 105969686},
            },
            "base": {"branch": "main", "sha": "a" * 40},
            "head": {"sha": "b" * 40},
            "author": {"id": 105969686, "login": "cv-superding"},
            "files": [{"path": "docs/state-machine.md", "status": "added"}],
        }
        code = main(["-i", str(self._write(payload)), "--repo-root", str(REPO_ROOT)])
        self.assertEqual(code, EXIT_ACCEPT)

    def test_rejects_wrong_repo(self):
        payload = {
            "schema_version": 1,
            "repository": {"id": 1, "node_id": "x", "owner": {"id": 105969686}},
            "base": {"branch": "main"},
            "author": {"id": 105969686, "login": "cv-superding"},
            "files": [{"path": "README.md", "status": "modified"}],
        }
        code = main(["-i", str(self._write(payload)), "--repo-root", str(REPO_ROOT)])
        self.assertEqual(code, EXIT_REJECT)

    def test_usage_error_on_missing_file(self):
        code = main(["-i", str(REPO_ROOT / "does-not-exist.json"), "--repo-root", str(REPO_ROOT)])
        self.assertEqual(code, EXIT_USAGE)

    def test_usage_error_on_broken_json(self):
        fh = tempfile.NamedTemporaryFile("w", suffix=".json", delete=False, encoding="utf-8")
        fh.write("{not json")
        fh.close()
        self.addCleanup(lambda: Path(fh.name).unlink(missing_ok=True))
        code = main(["-i", fh.name, "--repo-root", str(REPO_ROOT)])
        self.assertEqual(code, EXIT_USAGE)

    def test_usage_error_when_no_args(self):
        with self.assertRaises(SystemExit):
            main([])


class TestExamplesDirectory(unittest.TestCase):
    """examples/ 下的样例必须与其声明的预期一致。"""

    def test_examples_match_expectation(self):
        examples = REPO_ROOT / "tests" / "fixtures"
        if not examples.is_dir():
            self.skipTest("无 fixtures 目录")
        for path in sorted(examples.glob("*.json")):
            with self.subTest(example=path.name):
                data = json.loads(path.read_text(encoding="utf-8"))
                expected = data.pop("_expected_decision", None)
                self.assertIsNotNone(expected, f"{path.name} 缺少 _expected_decision")
                code = main(["-i", str(path), "--repo-root", str(REPO_ROOT)])
                self.assertEqual(
                    code, EXIT_ACCEPT if expected == "ACCEPT" else EXIT_REJECT
                )


if __name__ == "__main__":
    unittest.main()
