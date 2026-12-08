"""脚手架生成器测试（在临时目录中运行，不污染仓库）。"""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from tools.scaffold import ScaffoldError, scaffold, register_project

REPO_ROOT = Path(__file__).resolve().parent.parent


class ScaffoldTestBase(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.root = Path(self._tmp.name)
        # 模板目录仍指向真实仓库
        self._orig_templates = None

    def _scaffold(self, **kwargs):
        import tools.scaffold as sc

        sc.TEMPLATES = REPO_ROOT / "templates"
        return scaffold(repo_root=self.root, **kwargs)


class TestScaffoldSuccess(ScaffoldTestBase):
    def test_python_project(self):
        target = self._scaffold(
            login="alice", slug="hello", platform="python", owner_id=42,
            description="一个示例",
        )
        self.assertTrue((target / "README.md").is_file())
        self.assertTrue((target / "CHANGELOG.md").is_file())
        self.assertTrue((target / "build.bat").is_file())
        self.assertTrue((target / "build.sh").is_file())
        self.assertTrue((target / "src" / "main.py").is_file())
        self.assertTrue((target / "project.json").is_file())

    def test_placeholders_are_substituted(self):
        target = self._scaffold(
            login="alice", slug="hello", platform="python", owner_id=42,
            description="示例描述",
        )
        readme = (target / "README.md").read_text(encoding="utf-8")
        self.assertIn("hello", readme)
        self.assertIn("alice", readme)
        self.assertIn("示例描述", readme)
        self.assertNotIn("{{", readme)

        meta = json.loads((target / "project.json").read_text(encoding="utf-8"))
        self.assertEqual(meta["slug"], "hello")
        self.assertEqual(meta["owner"]["id"], 42)
        self.assertFalse(meta["release"]["verified"])

    def test_go_project(self):
        target = self._scaffold(login="bob", slug="go-tool", platform="go", owner_id=7)
        self.assertTrue((target / "go.mod").is_file())
        self.assertTrue((target / "cmd" / "app" / "main.go").is_file())
        mod = (target / "go.mod").read_text(encoding="utf-8")
        self.assertIn("projects/bob/go-tool", mod)

    def test_web_project(self):
        target = self._scaffold(login="carol", slug="site", platform="web", owner_id=9)
        self.assertTrue((target / "package.json").is_file())
        self.assertTrue((target / "scripts" / "build.mjs").is_file())
        pkg = json.loads((target / "package.json").read_text(encoding="utf-8"))
        self.assertEqual(pkg["name"], "site")

    def test_no_binary_or_dist_created(self):
        target = self._scaffold(login="alice", slug="hello", platform="python", owner_id=42)
        self.assertFalse((target / "dist").exists())
        self.assertFalse((target / "build").exists())


class TestScaffoldRejects(ScaffoldTestBase):
    def test_invalid_login(self):
        with self.assertRaises(ScaffoldError):
            self._scaffold(login="bad login", slug="hello", platform="python", owner_id=42)

    def test_invalid_slug_uppercase(self):
        with self.assertRaises(ScaffoldError):
            self._scaffold(login="alice", slug="Hello", platform="python", owner_id=42)

    def test_invalid_slug_traversal(self):
        with self.assertRaises(ScaffoldError):
            self._scaffold(login="alice", slug="../evil", platform="python", owner_id=42)

    def test_unsupported_platform(self):
        with self.assertRaises(ScaffoldError):
            self._scaffold(login="alice", slug="hello", platform="rust", owner_id=42)

    def test_owner_id_must_be_positive_int(self):
        for bad in (0, -1, "42", True):
            with self.assertRaises(ScaffoldError):
                self._scaffold(login="alice", slug="hello", platform="python", owner_id=bad)

    def test_newline_in_description(self):
        with self.assertRaises(ScaffoldError):
            self._scaffold(
                login="alice", slug="hello", platform="python", owner_id=42,
                description="a\nb",
            )

    def test_existing_dir_requires_force(self):
        self._scaffold(login="alice", slug="hello", platform="python", owner_id=42)
        with self.assertRaises(ScaffoldError):
            self._scaffold(login="alice", slug="hello", platform="python", owner_id=42)


class TestRegistry(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.path = Path(self._tmp.name) / "projects.json"
        self.path.write_text(
            json.dumps({"schema_version": 1, "projects": []}), encoding="utf-8"
        )

    def test_register(self):
        register_project(self.path, "alice", 42, "hello", "python")
        data = json.loads(self.path.read_text(encoding="utf-8"))
        self.assertEqual(len(data["projects"]), 1)
        self.assertEqual(data["projects"][0]["owner_id"], 42)

    def test_owner_scoped_slug(self):
        register_project(self.path, 'alice', 42, 'hello', 'python')
        register_project(self.path, 'bob', 7, 'hello', 'go')
        with self.assertRaises(ScaffoldError):
            register_project(self.path, 'alice', 42, 'hello', 'python')


if __name__ == "__main__":
    unittest.main()
