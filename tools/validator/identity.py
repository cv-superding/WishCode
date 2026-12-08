"""身份与仓库绑定校验。

核心不变量：
1. 仓库身份用 **immutable numeric ID** 判定；``full_name`` / ``login`` 只作展示。
2. 作者身份用 **immutable user ID** 判定；login 改名不改变所有权。
3. 未登记的作者 = 未知身份 = 失败关闭。
4. 身份映射与项目登记表本身属于受保护文件，公众 PR 不得修改。
"""

from __future__ import annotations

import re
from typing import Any, Dict, Iterable, List

from .errors import (
    AUTHOR_ID_INVALID,
    AUTHOR_MISSING,
    AUTHOR_UNKNOWN,
    DENY,
    FATAL,
    IDENTITY_FILE_TAMPER,
    LOGIN_DRIFT,
    LOGIN_INVALID,
    REGISTRY_TAMPER,
    REPO_BINDING_MISMATCH,
    SCHEMA_INVALID,
    Violation,
)

_LOGIN_RE = re.compile(r"^[A-Za-z0-9](?:[A-Za-z0-9]|-(?=[A-Za-z0-9])){0,38}$")
_SLUG_RE = re.compile(r"^[a-z0-9](?:[a-z0-9-]{0,38}[a-z0-9])?$")


def valid_login(login: Any) -> bool:
    return isinstance(login, str) and bool(_LOGIN_RE.match(login))


def valid_slug(slug: Any) -> bool:
    """项目 slug：小写字母数字与连字符，2~40 字符，不得含连续连字符。"""
    if not isinstance(slug, str) or not (2 <= len(slug) <= 40):
        return False
    if not _SLUG_RE.match(slug):
        return False
    if "--" in slug:
        return False
    return True


def _is_int_id(value: Any) -> bool:
    return isinstance(value, int) and not isinstance(value, bool) and value > 0


def verify_repository(policy: Dict[str, Any], actual: Dict[str, Any]) -> List[Violation]:
    """把策略中绑定的仓库与 GitHub API 返回的实际仓库比对。

    ``actual`` 至少应包含 ``id``、``node_id``、``owner.id``。
    任何不一致都拒绝——包括「同名但 ID 不同」的抢注/重建情形。
    """
    out: List[Violation] = []
    bound = policy.get("repository") or {}
    require_id = (policy.get("bindings") or {}).get("require_immutable_id_match", True)
    require_owner = (policy.get("bindings") or {}).get("require_owner_id_match", True)

    if not _is_int_id(bound.get("immutable_id")):
        out.append(Violation(SCHEMA_INVALID, FATAL, "policy/repo.json 缺少有效 immutable_id"))
        return out

    actual_id = actual.get("id")
    if not _is_int_id(actual_id):
        out.append(Violation(REPO_BINDING_MISMATCH, FATAL, "无法取得仓库 immutable ID"))
        return out

    if require_id and actual_id != bound["immutable_id"]:
        out.append(
            Violation(
                REPO_BINDING_MISMATCH,
                FATAL,
                f"仓库 immutable ID 不匹配：实际 {actual_id}，策略绑定 {bound['immutable_id']}",
            )
        )

    bound_node = bound.get("node_id")
    if bound_node and actual.get("node_id") and actual["node_id"] != bound_node:
        out.append(
            Violation(
                REPO_BINDING_MISMATCH,
                FATAL,
                f"仓库 node_id 不匹配：实际 {actual.get('node_id')}，策略绑定 {bound_node}",
            )
        )

    bound_owner = (bound.get("owner") or {}).get("immutable_id")
    actual_owner = (actual.get("owner") or {}).get("id")
    if require_owner:
        if not _is_int_id(bound_owner):
            out.append(Violation(SCHEMA_INVALID, FATAL, "policy/repo.json 缺少 owner immutable_id"))
        elif actual_owner != bound_owner:
            out.append(
                Violation(
                    REPO_BINDING_MISMATCH,
                    FATAL,
                    f"仓库 owner ID 不匹配：实际 {actual_owner}，策略绑定 {bound_owner}",
                )
            )
    return out


def resolve_author(
    identities: Dict[str, Any],
    author: Dict[str, Any] | None,
) -> tuple[Violation | None, int | None, str | None, str | None]:
    """把 PR 作者解析为 (违规, id, login, role)。

    未知作者返回 AUTHOR_UNKNOWN 违规，调用方必须拒绝。
    """
    if not author or not isinstance(author, dict):
        return Violation(AUTHOR_MISSING, FATAL, "缺少作者信息"), None, None, None

    uid = author.get("id")
    login = author.get("login")
    if not _is_int_id(uid):
        return Violation(AUTHOR_ID_INVALID, FATAL, "作者 ID 缺失或非法"), None, None, None
    if not valid_login(login):
        return Violation(LOGIN_INVALID, FATAL, "作者 login 非法"), uid, None, None

    for entry in identities.get("users") or []:
        if entry.get("id") == uid:
            if entry.get("login") != login:
                return (
                    Violation(
                        LOGIN_DRIFT,
                        DENY,
                        f"用户 {uid} 的 login 已由 '{entry.get('login')}' 变更为 '{login}'；"
                        "需维护者更新 policy/identities.json 后才可继续",
                    ),
                    uid,
                    login,
                    entry.get("role"),
                )
            return None, uid, login, entry.get("role")

    for entry in identities.get("trusted_collaborators") or []:
        if entry.get("id") == uid:
            if entry.get("login") != login:
                return (
                    Violation(LOGIN_DRIFT, DENY, f"协作者 {uid} 的 login 已变更"), uid, login,
                    entry.get("role", "maintainer"),
                )
            return None, uid, login, entry.get("role", "maintainer")

    return (
        Violation(AUTHOR_UNKNOWN, DENY, f"作者 {uid}/{login} 未在 policy/identities.json 登记"),
        uid,
        login,
        None,
    )


def find_project(registry: Dict[str, Any], owner_id: int, slug: str) -> Dict[str, Any] | None:
    for p in registry.get("projects") or []:
        if p.get("owner_id") == owner_id and p.get("slug") == slug:
            return p
    return None


def project_slug_taken(registry: Dict[str, Any], slug: str) -> bool:
    return any(p.get("slug") == slug for p in registry.get("projects") or [])


def tamper_checks(
    policy_paths: Dict[str, bool],
    author_role: str | None,
) -> List[Violation]:
    """策略/登记表/身份映射被改动时的判定。

    ``policy_paths`` 形如 {".github/workflows/ci.yml": True, ...}。
    只有 owner / maintainer 可以改动这些路径；maintainer 也不能改动
    ``policy/identities.json``（防止自我提权）。
    """
    out: List[Violation] = []
    role = author_role or "contributor"
    for path in policy_paths:
        if role == "owner":
            continue
        # maintainer 同样不得改动任何权限映射（policy/ 与 registry/），
        # 否则可以给自己或他人发放权限。
        if role == "maintainer" and not path.startswith(("policy/", "registry/")):
            continue
        code = IDENTITY_FILE_TAMPER if path.startswith("policy/") else REGISTRY_TAMPER
        out.append(
            Violation(
                code,
                DENY,
                f"角色 '{role}' 无权修改受保护文件 '{path}'",
                path,
            )
        )
    return out


def registry_self_reference(registry: Dict[str, Any], author_id: int) -> List[Violation]:
    """检查登记表是否把作者映射到不属于他的项目（防止自授权）。"""
    out: List[Violation] = []
    for p in registry.get("projects") or []:
        owners = p.get("co_owner_ids") or []
        if author_id in owners and p.get("owner_id") != author_id:
            out.append(
                Violation(
                    REGISTRY_TAMPER,
                    DENY,
                    f"项目 {p.get('slug')} 把 {author_id} 列为协作者，但所有者是 {p.get('owner_id')}",
                )
            )
    return out
