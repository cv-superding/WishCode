"""git diff 解析测试（使用真实 git 仓库，不执行任何项目代码）。"""

from __future__ import annotations

import os
import subprocess
import tempfile
import unittest
from pathlib import Path

from tools.ci.make_payload import PayloadError, parse_raw_z


def git(cwd: Path, *args: str) -> str:
    env = dict(os.environ)
    env.update(
        {
            "GIT_AUTHOR_NAME": "t",
            "GIT_AUTHOR_EMAIL": "t@example.com",
            "GIT_COMMITTER_NAME": "t",
            "GIT_COMMITTER_EMAIL": "t@example.com",
            "GIT_CONFIG_NOSYSTEM": "1",
        }
    )
    proc = subprocess.run(
        ["git", *args], cwd=cwd, capture_output=True, text=True, env=env, check=False
    )
    if proc.returncode != 0:
        raise AssertionError(f"git {' '.join(args)}: {proc.stderr}")
    return proc.stdout


class TestParseRawZ(unittest.TestCase):
    def test_added_and_modified(self):
        raw = (
            b":000000 100644 0000000 1111111 A\x00projects/a/x.py\x00"
            b":100644 100644 2222222 3333333 M\x00README.md\x00"
        )
        files = parse_raw_z(raw)
        self.assertEqual(len(files), 2)
        self.assertEqual(files[0]["status"], "added")
        self.assertEqual(files[0]["path"], "projects/a/x.py")
        self.assertEqual(files[1]["status"], "modified")

    def test_symlink_mode_preserved(self):
        raw = b":000000 120000 0000000 1111111 A\x00projects/a/link\x00"
        files = parse_raw_z(raw)
        self.assertEqual(files[0]["mode"], "120000")

    def test_submodule_mode_preserved(self):
        raw = b":000000 160000 0000000 1111111 A\x00projects/a/sub\x00"
        files = parse_raw_z(raw)
        self.assertEqual(files[0]["mode"], "160000")

    def test_rename(self):
        raw = b":100644 100644 aaa bbb R100\x00old/x.py\x00new/x.py\x00"
        files = parse_raw_z(raw)
        self.assertEqual(len(files), 1)
        self.assertEqual(files[0]["status"], "renamed")
        self.assertEqual(files[0]["path"], "new/x.py")
        self.assertEqual(files[0]["previous_path"], "old/x.py")

    def test_deleted(self):
        raw = b":100644 000000 aaa 0000000 D\x00gone.txt\x00"
        files = parse_raw_z(raw)
        self.assertEqual(files[0]["status"], "removed")

    def test_non_ascii_path(self):
        raw = b":000000 100644 0000000 aaa A\x00projects/a/\xe8\xaf\xb4\xe6\x98\x8e.md\x00"
        files = parse_raw_z(raw)
        self.assertEqual(files[0]["path"], "projects/a/说明.md")

    def test_unknown_status_rejected(self):
        with self.assertRaises(PayloadError):
            parse_raw_z(b":100644 100644 aaa bbb X\x00x\x00")

    def test_truncated_input_rejected(self):
        with self.assertRaises(PayloadError):
            parse_raw_z(b":100644 100644 aaa bbb M\x00")

    def test_bad_header_rejected(self):
        with self.assertRaises(PayloadError):
            parse_raw_z(b"garbage\x00x\x00")


class TestRealGitRepo(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.repo = Path(self._tmp.name)
        git(self.repo, "init", "-q")
        (self.repo / "README.md").write_text("x\n", encoding="utf-8")
        git(self.repo, "add", ".")
        git(self.repo, "commit", "-qm", "init")

    def test_detects_real_changes(self):
        (self.repo / "new.txt").write_text("y\n", encoding="utf-8")
        git(self.repo, "add", ".")
        git(self.repo, "commit", "-qm", "add")
        raw = subprocess.run(
            ["git", "diff", "--raw", "-z", "--find-renames", "HEAD~1...HEAD"],
            cwd=self.repo, capture_output=True, check=True,
        ).stdout
        files = parse_raw_z(raw)
        self.assertEqual([f["path"] for f in files], ["new.txt"])
        self.assertEqual(files[0]["status"], "added")

    def test_detects_symlink(self):
        # 直接写入 git 索引，避免依赖 Windows 开发者模式/管理员权限
        blob = subprocess.run(
            ["git", "hash-object", "-w", "--stdin"],
            cwd=self.repo, input="README.md", capture_output=True, text=True, check=True,
        ).stdout.strip()
        git(self.repo, "update-index", "--add", "--cacheinfo", f"120000,{blob},link")
        git(self.repo, "commit", "-qm", "link")
        raw = subprocess.run(
            ["git", "diff", "--raw", "-z", "HEAD~1...HEAD"],
            cwd=self.repo, capture_output=True, check=True,
        ).stdout
        files = parse_raw_z(raw)
        self.assertEqual(files[0]["path"], "link")
        self.assertEqual(files[0]["mode"], "120000")

    def test_detects_submodule_gitlink(self):
        git(
            self.repo, "update-index", "--add", "--cacheinfo",
            f"160000,{'1' * 40},vendor/sub",
        )
        git(self.repo, "commit", "-qm", "submodule")
        raw = subprocess.run(
            ["git", "diff", "--raw", "-z", "HEAD~1...HEAD"],
            cwd=self.repo, capture_output=True, check=True,
        ).stdout
        files = parse_raw_z(raw)
        self.assertEqual(files[0]["mode"], "160000")


if __name__ == "__main__":
    unittest.main()
