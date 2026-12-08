"""身份解析与仓库绑定测试。"""

from __future__ import annotations

import copy
import unittest

from tools.validator import identity
from tools.validator.errors import (
    AUTHOR_ID_INVALID,
    AUTHOR_MISSING,
    AUTHOR_UNKNOWN,
    LOGIN_DRIFT,
    LOGIN_INVALID,
    REPO_BINDING_MISMATCH,
    SCHEMA_INVALID,
)

POLICY = {
    "schema_version": 1,
    "repository": {
        "immutable_id": 1488552932,
        "node_id": "R_kgDOWLmD5A",
        "full_name": "cv-superding/WishCode",
        "owner": {"immutable_id": 105969686, "login": "cv-superding"},
    },
    "bindings": {"require_immutable_id_match": True, "require_owner_id_match": True},
}

IDENTITIES = {
    "schema_version": 1,
    "users": [
        {"id": 105969686, "login": "cv-superding", "role": "owner"},
        {"id": 42, "login": "alice", "role": "contributor"},
    ],
    "trusted_collaborators": [
        {"id": 99, "login": "bob", "role": "maintainer"},
    ],
}


def codes(violations):
    return [v.code for v in violations]


class TestRepositoryBinding(unittest.TestCase):
    def test_exact_match(self):
        actual = {"id": 1488552932, "node_id": "R_kgDOWLmD5A", "owner": {"id": 105969686}}
        self.assertEqual(identity.verify_repository(POLICY, actual), [])

    def test_id_mismatch_same_name(self):
        # 同名但 ID 不同：典型的仓库被删除后重建 / 抢注
        actual = {"id": 999, "node_id": "R_kgDOWLmD5A", "owner": {"id": 105969686}}
        self.assertEqual(codes(identity.verify_repository(POLICY, actual)), [REPO_BINDING_MISMATCH])

    def test_owner_id_mismatch(self):
        actual = {"id": 1488552932, "node_id": "R_kgDOWLmD5A", "owner": {"id": 1}}
        self.assertEqual(codes(identity.verify_repository(POLICY, actual)), [REPO_BINDING_MISMATCH])

    def test_missing_actual_id(self):
        self.assertEqual(
            codes(identity.verify_repository(POLICY, {"owner": {"id": 105969686}})),
            [REPO_BINDING_MISMATCH],
        )

    def test_policy_missing_id(self):
        broken = copy.deepcopy(POLICY)
        del broken["repository"]["immutable_id"]
        self.assertEqual(codes(identity.verify_repository(broken, {"id": 1})), [SCHEMA_INVALID])

    def test_renamed_repo_still_matches_by_id(self):
        # 所有者改名 login 但 ID 不变 -> 仍然通过
        policy = copy.deepcopy(POLICY)
        policy["repository"]["full_name"] = "newowner/WishCode"
        actual = {"id": 1488552932, "node_id": "R_kgDOWLmD5A", "owner": {"id": 105969686}}
        self.assertEqual(identity.verify_repository(policy, actual), [])


class TestAuthorResolution(unittest.TestCase):
    def test_known_owner(self):
        v, uid, login, role = identity.resolve_author(
            IDENTITIES, {"id": 105969686, "login": "cv-superding"}
        )
        self.assertIsNone(v)
        self.assertEqual((uid, login, role), (105969686, "cv-superding", "owner"))

    def test_known_contributor(self):
        v, uid, login, role = identity.resolve_author(IDENTITIES, {"id": 42, "login": "alice"})
        self.assertIsNone(v)
        self.assertEqual(role, "contributor")

    def test_unknown_author_fails_closed(self):
        v, uid, login, role = identity.resolve_author(IDENTITIES, {"id": 777, "login": "mallory"})
        self.assertEqual(v.code, AUTHOR_UNKNOWN)
        self.assertIsNone(role)

    def test_missing_author(self):
        v, *_ = identity.resolve_author(IDENTITIES, None)
        self.assertEqual(v.code, AUTHOR_MISSING)

    def test_bad_id(self):
        v, *_ = identity.resolve_author(IDENTITIES, {"id": "42", "login": "alice"})
        self.assertEqual(v.code, AUTHOR_ID_INVALID)

    def test_bool_id_rejected(self):
        # Python 中 True == 1，必须显式排除
        v, *_ = identity.resolve_author(IDENTITIES, {"id": True, "login": "alice"})
        self.assertEqual(v.code, AUTHOR_ID_INVALID)

    def test_bad_login(self):
        v, *_ = identity.resolve_author(IDENTITIES, {"id": 42, "login": "ali ce"})
        self.assertEqual(v.code, LOGIN_INVALID)

    def test_login_drift(self):
        v, uid, login, role = identity.resolve_author(IDENTITIES, {"id": 42, "login": "alice-new"})
        self.assertEqual(v.code, LOGIN_DRIFT)
        self.assertEqual(role, "contributor")

    def test_login_case_insensitive_match(self):
        # GitHub login 大小写不敏感，但显示名可能变；这里要求完全一致以显式暴露漂移
        v, *_ = identity.resolve_author(IDENTITIES, {"id": 42, "login": "Alice"})
        self.assertEqual(v.code, LOGIN_DRIFT)

    def test_trusted_collaborator(self):
        v, uid, login, role = identity.resolve_author(IDENTITIES, {"id": 99, "login": "bob"})
        self.assertIsNone(v)
        self.assertEqual(role, "maintainer")


class TestLoginAndSlugValidation(unittest.TestCase):
    def test_valid_logins(self):
        for name in ["a", "cv-superding", "user123", "a-b-c"]:
            self.assertTrue(identity.valid_login(name), name)

    def test_invalid_logins(self):
        for name in ["-a", "a-", "a--b", "", "a b", "a_b", "a" * 40, None, 42]:
            self.assertFalse(identity.valid_login(name), repr(name))

    def test_valid_slugs(self):
        for slug in ["hello", "my-tool", "a1", "x9-y"]:
            self.assertTrue(identity.valid_slug(slug), slug)

    def test_invalid_slugs(self):
        for slug in ["Hello", "a", "a--b", "-a", "a-", "a b", "a/b", "", None]:
            self.assertFalse(identity.valid_slug(slug), repr(slug))


class TestTamperChecks(unittest.TestCase):
    def test_contributor_cannot_touch_policy(self):
        vs = identity.tamper_checks({"policy/repo.json": True}, "contributor")
        self.assertEqual(len(vs), 1)

    def test_contributor_cannot_touch_workflow(self):
        vs = identity.tamper_checks({".github/workflows/ci.yml": True}, "contributor")
        self.assertEqual(len(vs), 1)

    def test_maintainer_cannot_touch_identities(self):
        vs = identity.tamper_checks({"policy/identities.json": True}, "maintainer")
        self.assertEqual(len(vs), 1)

    def test_maintainer_cannot_touch_any_permission_surface(self):
        for path in ("policy/repo.json", "registry/projects.json"):
            vs = identity.tamper_checks({path: True}, "maintainer")
            self.assertEqual(len(vs), 1, path)

    def test_maintainer_can_touch_workflow(self):
        vs = identity.tamper_checks({".github/workflows/ci.yml": True}, "maintainer")
        self.assertEqual(vs, [])

    def test_owner_can_touch_anything(self):
        vs = identity.tamper_checks(
            {"policy/identities.json": True, ".github/workflows/ci.yml": True}, "owner"
        )
        self.assertEqual(vs, [])


if __name__ == "__main__":
    unittest.main()
