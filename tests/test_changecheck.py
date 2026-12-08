"""变更范围判定端到端测试。"""

from __future__ import annotations

import copy
import unittest

from tools.validator.changecheck import evaluate
from tools.validator.errors import (
    AUTHOR_UNKNOWN,
    BASE_BRANCH_NOT_ALLOWED,
    CASE_CONFLICT,
    DELETION_NOT_ALLOWED,
    NOT_PROJECT_OWNER,
    OUTSIDE_ALLOWLIST,
    PARENT_TRAVERSAL,
    PROJECT_SLUG_INVALID,
    PROJECT_UNREGISTERED,
    PROTECTED_PATH,
    REPO_BINDING_MISMATCH,
    SCHEMA_INVALID,
    SUBMODULE,
    SYMLINK,
    TOO_MANY_FILES,
)

POLICY = {
    "schema_version": 1,
    "repository": {
        "immutable_id": 1488552932,
        "node_id": "R_kgDOWLmD5A",
        "full_name": "cv-superding/WishCode",
        "owner": {"immutable_id": 105969686, "login": "cv-superding"},
    },
    "allowed_base_branches": ["main"],
    "bindings": {"require_immutable_id_match": True, "require_owner_id_match": True},
    "protected_paths": [".github/", "policy/", "registry/", "tools/", "README.md"],
    "project_root": "projects/",
}

IDENTITIES = {
    "schema_version": 1,
    "users": [
        {"id": 105969686, "login": "cv-superding", "role": "owner"},
        {"id": 42, "login": "alice", "role": "contributor"},
    ],
    "trusted_collaborators": [{"id": 99, "login": "bob", "role": "maintainer"}],
}

REGISTRY = {
    "schema_version": 1,
    "projects": [
        {"owner_id": 42, "slug": "hello", "platform": "python", "directory": "projects/alice/hello"},
        {"owner_id": 105969686, "slug": "wishcode-demo", "platform": "go", "directory": "projects/cv-superding/wishcode-demo"},
    ],
}


def payload(author=None, files=None, repo=None, branch="main", limits=None):
    p = {
        "schema_version": 1,
        "repository": repo
        or {"id": 1488552932, "node_id": "R_kgDOWLmD5A", "owner": {"id": 105969686}},
        "base": {"branch": branch, "sha": "a" * 40},
        "head": {"sha": "b" * 40},
        "author": author or {"id": 42, "login": "alice"},
        "files": files if files is not None else [{"path": "projects/alice/hello/src/main.py", "status": "modified"}],
    }
    if limits:
        p["limits"] = limits
    return p


def run(p, policy=POLICY, identities=IDENTITIES, registry=REGISTRY):
    return evaluate(p, policy, identities, registry)


def codes(report):
    return {v.code for v in report.violations}


class TestHappyPath(unittest.TestCase):
    def test_contributor_edits_own_project(self):
        r = run(payload())
        self.assertEqual(r.decision, "ACCEPT", r.as_dict())

    def test_contributor_adds_file(self):
        r = run(payload(files=[{"path": "projects/alice/hello/src/new.py", "status": "added"}]))
        self.assertEqual(r.decision, "ACCEPT")

    def test_owner_edits_infrastructure(self):
        r = run(
            payload(
                author={"id": 105969686, "login": "cv-superding"},
                files=[{"path": "README.md", "status": "modified"}],
            )
        )
        self.assertEqual(r.decision, "ACCEPT")

    def test_maintainer_without_project_grant_is_rejected(self):
        r = run(
            payload(
                author={"id": 99, "login": "bob"},
                files=[{"path": "projects/alice/hello/src/x.py", "status": "modified"}],
            )
        )
        self.assertEqual(r.decision, "REJECT")


class TestFailClosed(unittest.TestCase):
    def test_unknown_author(self):
        r = run(payload(author={"id": 777, "login": "mallory"}))
        self.assertEqual(r.decision, "REJECT")
        self.assertIn(AUTHOR_UNKNOWN, codes(r))

    def test_repo_id_mismatch(self):
        r = run(payload(repo={"id": 1, "node_id": "x", "owner": {"id": 105969686}}))
        self.assertEqual(r.decision, "REJECT")
        self.assertIn(REPO_BINDING_MISMATCH, codes(r))

    def test_bad_branch(self):
        r = run(payload(branch="dev"))
        self.assertEqual(r.decision, "REJECT")
        self.assertIn(BASE_BRANCH_NOT_ALLOWED, codes(r))

    def test_schema_missing_files(self):
        p = payload()
        del p["files"]
        self.assertEqual(codes(run(p)), {SCHEMA_INVALID})

    def test_schema_not_object(self):
        self.assertEqual(codes(run(["not", "an", "object"])), {"INPUT_MALFORMED"})

    def test_schema_bad_status(self):
        r = run(payload(files=[{"path": "projects/alice/hello/x", "status": "weird"}]))
        self.assertIn(SCHEMA_INVALID, codes(r))

    def test_schema_renamed_without_source(self):
        r = run(payload(files=[{"path": "projects/alice/hello/x", "status": "renamed"}]))
        self.assertIn(SCHEMA_INVALID, codes(r))


class TestOwnership(unittest.TestCase):
    def test_contributor_cannot_touch_other_user_dir(self):
        r = run(payload(files=[{"path": "projects/bob/his-proj/src/a.py", "status": "modified"}]))
        self.assertEqual(r.decision, "REJECT")
        self.assertIn(NOT_PROJECT_OWNER, codes(r))

    def test_contributor_cannot_touch_other_project(self):
        r = run(payload(files=[{"path": "projects/alice/other/src/a.py", "status": "modified"}]))
        self.assertEqual(r.decision, "REJECT")
        self.assertIn(PROJECT_UNREGISTERED, codes(r))

    def test_unregistered_slug_rejected(self):
        r = run(payload(files=[{"path": "projects/alice/newthing/src/a.py", "status": "added"}]))
        self.assertIn(PROJECT_UNREGISTERED, codes(r))

    def test_invalid_slug_rejected(self):
        r = run(payload(files=[{"path": "projects/alice/Hello_World/src/a.py", "status": "added"}]))
        self.assertIn(PROJECT_SLUG_INVALID, codes(r))

    def test_login_case_must_match(self):
        r = run(payload(files=[{"path": "projects/Alice/hello/src/a.py", "status": "modified"}]))
        self.assertEqual(r.decision, "REJECT")

    def test_deletion_rejected_for_contributor(self):
        r = run(payload(files=[{"path": "projects/alice/hello/src/old.py", "status": "removed"}]))
        self.assertIn(DELETION_NOT_ALLOWED, codes(r))

    def test_owner_may_delete(self):
        r = run(
            payload(
                author={"id": 105969686, "login": "cv-superding"},
                files=[{"path": "projects/wishcode-demo/src/old.go", "status": "removed"}],
            )
        )
        self.assertEqual(r.decision, "ACCEPT")


class TestProtectedPaths(unittest.TestCase):
    def test_contributor_cannot_edit_policy(self):
        r = run(payload(files=[{"path": "policy/identities.json", "status": "modified"}]))
        self.assertIn(PROTECTED_PATH, codes(r))

    def test_contributor_cannot_edit_workflow(self):
        r = run(payload(files=[{"path": ".github/workflows/ci.yml", "status": "modified"}]))
        self.assertEqual(r.decision, "REJECT")

    def test_contributor_cannot_edit_registry(self):
        r = run(payload(files=[{"path": "registry/projects.json", "status": "modified"}]))
        self.assertIn(PROTECTED_PATH, codes(r))

    def test_maintainer_cannot_edit_identities(self):
        r = run(
            payload(
                author={"id": 99, "login": "bob"},
                files=[{"path": "policy/identities.json", "status": "modified"}],
            )
        )
        self.assertIn(PROTECTED_PATH, codes(r))

    def test_maintainer_cannot_add_self_to_registry(self):
        r = run(
            payload(
                author={"id": 99, "login": "bob"},
                files=[{"path": "registry/projects.json", "status": "modified"}],
            )
        )
        self.assertEqual(r.decision, "REJECT")

    def test_owner_can_edit_policy(self):
        r = run(
            payload(
                author={"id": 105969686, "login": "cv-superding"},
                files=[{"path": "policy/identities.json", "status": "modified"}],
            )
        )
        self.assertEqual(r.decision, "ACCEPT")


class TestPathAttacks(unittest.TestCase):
    def test_traversal_in_change(self):
        r = run(payload(files=[{"path": "projects/alice/hello/../../../etc/passwd", "status": "added"}]))
        self.assertIn(PARENT_TRAVERSAL, codes(r))

    def test_symlink_mode(self):
        r = run(
            payload(
                files=[
                    {
                        "path": "projects/alice/hello/link",
                        "status": "added",
                        "mode": "120000",
                    }
                ]
            )
        )
        self.assertIn(SYMLINK, codes(r))

    def test_submodule_mode(self):
        r = run(
            payload(
                files=[
                    {
                        "path": "projects/alice/hello/sub",
                        "status": "added",
                        "mode": "160000",
                    }
                ]
            )
        )
        self.assertIn(SUBMODULE, codes(r))

    def test_case_conflict_between_files(self):
        r = run(
            payload(
                files=[
                    {"path": "projects/alice/hello/src/A.py", "status": "added"},
                    {"path": "projects/alice/hello/src/a.py", "status": "added"},
                ]
            )
        )
        self.assertIn(CASE_CONFLICT, codes(r))

    def test_rename_source_outside_own_dir(self):
        r = run(
            payload(
                files=[
                    {
                        "path": "projects/alice/hello/src/moved.py",
                        "status": "renamed",
                        "previous_path": "projects/bob/other/src/x.py",
                    }
                ]
            )
        )
        self.assertEqual(r.decision, "REJECT")


class TestLimits(unittest.TestCase):
    def test_too_many_files(self):
        files = [
            {"path": f"projects/alice/hello/src/f{i}.py", "status": "added"} for i in range(5)
        ]
        r = run(payload(files=files, limits={"max_files": 3}))
        self.assertIn(TOO_MANY_FILES, codes(r))

    def test_within_limit(self):
        files = [
            {"path": f"projects/alice/hello/src/f{i}.py", "status": "added"} for i in range(2)
        ]
        r = run(payload(files=files, limits={"max_files": 3}))
        self.assertEqual(r.decision, "ACCEPT")

    def test_payload_cannot_raise_policy_limit(self):
        # payload 自称上限 9999，但 policy 只有 3：必须以 policy 为准
        policy = copy.deepcopy(POLICY)
        policy["limits"] = {"max_files_per_change": 3}
        files = [
            {"path": f"projects/alice/hello/src/f{i}.py", "status": "added"} for i in range(5)
        ]
        r = run(payload(files=files, limits={"max_files": 9999}), policy=policy)
        self.assertIn(TOO_MANY_FILES, codes(r))

    def test_payload_may_lower_policy_limit(self):
        policy = copy.deepcopy(POLICY)
        policy["limits"] = {"max_files_per_change": 100}
        files = [
            {"path": f"projects/alice/hello/src/f{i}.py", "status": "added"} for i in range(5)
        ]
        r = run(payload(files=files, limits={"max_files": 2}), policy=policy)
        self.assertIn(TOO_MANY_FILES, codes(r))


class TestEmptyChange(unittest.TestCase):
    def test_empty_file_list_is_accepted_but_noted(self):
        r = run(payload(files=[]))
        self.assertEqual(r.decision, "ACCEPT")
        self.assertEqual(r.checked_paths, [])


if __name__ == "__main__":
    unittest.main()
