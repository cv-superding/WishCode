"""路径安全规则测试。"""

from __future__ import annotations

import unittest

from tools.validator import pathcheck
from tools.validator.errors import (
    ABSOLUTE_PATH,
    BACKSLASH,
    CASE_CONFLICT,
    CONTROL_CHAR,
    CURRENT_DIR,
    DRIVE_LETTER,
    EMPTY_PATH,
    EMPTY_SEGMENT,
    GIT_DIR,
    HIDDEN_PATH,
    INVISIBLE_CHAR,
    PARENT_TRAVERSAL,
    SUBMODULE,
    SYMLINK,
    UNC_PATH,
    UNICODE_CONFUSABLE,
    WINDOWS_RESERVED,
    WINDOWS_TRAILING,
)


def codes(path: str) -> set[str]:
    return {v.code for v in pathcheck.validate_path(path)}


class TestRejectsMaliciousPaths(unittest.TestCase):
    def test_empty(self):
        self.assertIn(EMPTY_PATH, codes(""))

    def test_backslash(self):
        self.assertIn(BACKSLASH, codes("projects/a/..\\..\\etc"))

    def test_absolute(self):
        self.assertIn(ABSOLUTE_PATH, codes("/etc/passwd"))

    def test_drive_letter(self):
        self.assertIn(DRIVE_LETTER, codes("C:/Windows/System32"))

    def test_drive_letter_lowercase(self):
        self.assertIn(DRIVE_LETTER, codes("d:evil.txt"))

    def test_unc(self):
        self.assertIn(UNC_PATH, codes("//server/share/x"))

    def test_parent_traversal(self):
        self.assertIn(PARENT_TRAVERSAL, codes("projects/a/../../b"))

    def test_nested_traversal(self):
        self.assertIn(PARENT_TRAVERSAL, codes("projects/a/src/../../../../etc"))

    def test_current_dir(self):
        self.assertIn(CURRENT_DIR, codes("projects/a/./x"))

    def test_empty_segment(self):
        self.assertIn(EMPTY_SEGMENT, codes("projects//a/x"))

    def test_trailing_slash(self):
        self.assertIn(EMPTY_SEGMENT, codes("projects/a/"))

    def test_control_char(self):
        self.assertIn(CONTROL_CHAR, codes("projects/a/x\x00y"))

    def test_newline(self):
        self.assertIn(CONTROL_CHAR, codes("projects/a/x\ny"))

    def test_invisible_zero_width(self):
        self.assertIn(INVISIBLE_CHAR, codes("projects/a/ma\u200bin.py"))

    def test_invisible_rtl_override(self):
        self.assertIn(INVISIBLE_CHAR, codes("projects/a/\u202egnp.exe"))

    def test_git_dir(self):
        self.assertIn(GIT_DIR, codes(".git/config"))

    def test_github_dir_is_not_a_path_hazard(self):
        # .github 的写权限由角色化受保护路径规则控制，不在此处判死
        self.assertEqual(codes(".github/workflows/ci.yml"), set())

    def test_nested_git(self):
        self.assertIn(GIT_DIR, codes("projects/a/src/.git/hooks/pre-commit"))

    def test_windows_reserved(self):
        self.assertIn(WINDOWS_RESERVED, codes("projects/a/CON"))

    def test_windows_reserved_with_ext(self):
        self.assertIn(WINDOWS_RESERVED, codes("projects/a/aux.txt"))

    def test_windows_reserved_com(self):
        self.assertIn(WINDOWS_RESERVED, codes("projects/a/com1"))

    def test_windows_trailing_dot(self):
        self.assertIn(WINDOWS_TRAILING, codes("projects/a/evil."))

    def test_windows_trailing_space(self):
        self.assertIn(WINDOWS_TRAILING, codes("projects/a/evil "))

    def test_hidden_dir(self):
        self.assertIn(HIDDEN_PATH, codes("projects/a/.ssh/id_rsa"))

    def test_hidden_nested(self):
        self.assertIn(HIDDEN_PATH, codes("projects/a/src/.env"))

    def test_confusable_cyrillic(self):
        # 西里尔 'а' 与拉丁 'a'
        self.assertIn(UNICODE_CONFUSABLE, codes("projects/\u0430dmin/x"))

    def test_confusable_fullwidth(self):
        self.assertIn(UNICODE_CONFUSABLE, codes("projects/a/\uff41bc.py"))


class TestAllowsNormalPaths(unittest.TestCase):
    def test_simple(self):
        self.assertEqual(codes("projects/alice/hello/src/main.py"), set())

    def test_readme(self):
        self.assertEqual(codes("projects/alice/hello/README.md"), set())

    def test_deep_but_ok(self):
        self.assertEqual(
            codes("projects/alice/hello/src/pkg/mod/deep/file.ts"), set()
        )

    def test_gitignore_allowed(self):
        self.assertEqual(codes("projects/alice/hello/.gitignore"), set())

    def test_gitattributes_allowed(self):
        self.assertEqual(codes("projects/alice/hello/.gitattributes"), set())

    def test_cjk_name_allowed_when_not_mixed(self):
        # 纯中文文件名不构成混淆
        self.assertEqual(codes("projects/alice/hello/docs/说明.md"), set())


class TestCaseConflicts(unittest.TestCase):
    def test_simple_case_conflict(self):
        vs = pathcheck.detect_case_conflicts(["a/b.txt", "a/B.txt"])
        self.assertEqual([v.code for v in vs], [CASE_CONFLICT])

    def test_confusable_conflict(self):
        # 拉丁 a 与西里尔 а
        vs = pathcheck.detect_case_conflicts(["projects/a/x.py", "projects/\u0430/x.py"])
        self.assertEqual([v.code for v in vs], [CASE_CONFLICT])

    def test_no_conflict(self):
        self.assertEqual(pathcheck.detect_case_conflicts(["a/b.txt", "a/c.txt"]), [])


class TestGitModes(unittest.TestCase):
    def test_symlink(self):
        vs = pathcheck.validate_git_mode("projects/a/link", "120000")
        self.assertEqual([v.code for v in vs], [SYMLINK])

    def test_submodule(self):
        vs = pathcheck.validate_git_mode("projects/a/sub", "160000")
        self.assertEqual([v.code for v in vs], [SUBMODULE])

    def test_regular(self):
        self.assertEqual(pathcheck.validate_git_mode("projects/a/x.py", "100644"), [])

    def test_executable_allowed(self):
        self.assertEqual(pathcheck.validate_git_mode("projects/a/run.sh", "100755"), [])

    def test_unknown_mode(self):
        vs = pathcheck.validate_git_mode("projects/a/x", "999999")
        self.assertEqual(len(vs), 1)


class TestLengthLimits(unittest.TestCase):
    def test_too_long(self):
        long_path = "projects/a/" + ("x" * 300)
        self.assertIn("PATH_TOO_LONG", codes(long_path))

    def test_too_many_segments(self):
        deep = "projects/a/" + "/".join(f"s{i}" for i in range(40))
        self.assertIn("TOO_MANY_SEGMENTS", codes(deep))


if __name__ == "__main__":
    unittest.main()
