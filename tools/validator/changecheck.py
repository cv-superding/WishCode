"""变更范围（change scope）校验。

输入是一个 **纯数据** 的 JSON 对象（见 tools/README.md 的 schema）。本模块
不访问网络、不读取 checkout，只根据传入的事实做判定。

失败关闭的具体含义：
* schema 不合法 → 拒绝
* 任何路径无法判定归属 → 拒绝
* 作者角色不足以修改该路径 → 拒绝
"""

from __future__ import annotations

from typing import Any, Dict, List, Tuple

from . import identity, pathcheck
from .errors import (
    BASE_BRANCH_NOT_ALLOWED,
    DELETION_NOT_ALLOWED,
    DENY,
    FATAL,
    INPUT_MALFORMED,
    NOT_PROJECT_OWNER,
    OUTSIDE_ALLOWLIST,
    PROJECT_SLUG_INVALID,
    PROJECT_UNREGISTERED,
    PROTECTED_PATH,
    RENAME_SOURCE_INVALID,
    SCHEMA_INVALID,
    TOO_MANY_FILES,
    Report,
    Violation,
)

DEFAULT_MAX_FILES = 500
VALID_STATUSES = {"added", "modified", "removed", "renamed", "copied"}


def _is_int(value: Any) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


def validate_schema(payload: Any) -> List[Violation]:
    """手工 schema 校验（不引入第三方依赖）。"""
    out: List[Violation] = []

    def bad(detail: str, path: str | None = None) -> None:
        out.append(Violation(SCHEMA_INVALID, FATAL, detail, path))

    if not isinstance(payload, dict):
        out.append(Violation(INPUT_MALFORMED, FATAL, "输入必须是 JSON 对象"))
        return out

    if payload.get("schema_version") != 1:
        bad("schema_version 必须为 1")

    repo = payload.get("repository")
    if not isinstance(repo, dict):
        bad("缺少 repository 对象")
    else:
        if not _is_int(repo.get("id")):
            bad("repository.id 必须是正整数")
        if not isinstance(repo.get("owner"), dict) or not _is_int(
            (repo.get("owner") or {}).get("id")
        ):
            bad("repository.owner.id 必须是正整数")

    base = payload.get("base")
    if not isinstance(base, dict) or not isinstance(base.get("branch"), str):
        bad("缺少 base.branch")

    author = payload.get("author")
    if not isinstance(author, dict):
        bad("缺少 author 对象")
    else:
        if not _is_int(author.get("id")):
            bad("author.id 必须是正整数")
        if not isinstance(author.get("login"), str):
            bad("author.login 必须是字符串")

    files = payload.get("files")
    if not isinstance(files, list):
        bad("files 必须是数组")
        return out
    for i, f in enumerate(files):
        if not isinstance(f, dict):
            bad(f"files[{i}] 必须是对象")
            continue
        if not isinstance(f.get("path"), str) or f.get("path") == "":
            bad(f"files[{i}].path 必须是非空字符串")
        if f.get("status") not in VALID_STATUSES:
            bad(f"files[{i}].status 非法：{f.get('status')!r}")
        if f.get("status") == "renamed" and not isinstance(f.get("previous_path"), str):
            bad(f"files[{i}] 为 renamed 但缺少 previous_path")
    return out


def _project_dir_owner_ok(
    segments: List[str],
    author_login: str,
    author_id: int,
    registry: Dict[str, Any],
    project_root: str,
) -> Tuple[bool, List[Violation], str | None]:
    """判定 projects/<login>/<slug>/... 是否属于作者。"""
    out: List[Violation] = []
    # segments[0] 应为 project_root（projects）
    if len(segments) < 3:
        return False, [Violation(OUTSIDE_ALLOWLIST, DENY, "项目路径层级不足 projects/<login>/<slug>/")], None

    dir_login, slug = segments[1], segments[2]

    if not identity.valid_login(dir_login):
        return False, [Violation(PROJECT_SLUG_INVALID, DENY, f"目录名 '{dir_login}' 不是合法 GitHub login")], None
    if not identity.valid_slug(slug):
        return False, [Violation(PROJECT_SLUG_INVALID, DENY, f"项目 slug '{slug}' 不合法")], None

    # 必须逐字符精确匹配：Windows/macOS 文件系统大小写不敏感，
    # projects/Alice 与 projects/alice 可能是同一个目录，折叠比较会放过混淆。
    if dir_login != author_login:
        return False, [
            Violation(
                NOT_PROJECT_OWNER,
                DENY,
                f"作者 '{author_login}' 不得修改 '{dir_login}' 名下的项目",
            )
        ], slug

    entry = identity.find_project(registry, author_id, slug)
    if entry is None:
        return False, [
            Violation(
                PROJECT_UNREGISTERED,
                DENY,
                f"项目 '{author_login}/{slug}' 未在 registry/projects.json 登记，"
                "需先由自动化受理创建",
            )
        ], slug

    if entry.get("owner_id") != author_id:
        return False, [
            Violation(NOT_PROJECT_OWNER, DENY, f"项目 '{slug}' 的 owner_id 与作者不一致")
        ], slug

    return True, out, slug


def evaluate(
    payload: Any,
    policy: Dict[str, Any],
    identities: Dict[str, Any],
    registry: Dict[str, Any],
) -> Report:
    """执行完整校验并返回 Report。"""
    report = Report()
    report.repo_id = (payload or {}).get("repository", {}).get("id") if isinstance(payload, dict) else None

    schema_problems = validate_schema(payload)
    if schema_problems:
        for v in schema_problems:
            report.add(v)
        return report.finalize()

    assert isinstance(payload, dict)

    # 1) 仓库绑定
    for v in identity.verify_repository(policy, payload["repository"]):
        report.add(v)

    # 2) base 分支
    allowed_branches = policy.get("allowed_base_branches") or ["main"]
    base_branch = payload["base"]["branch"]
    if base_branch not in allowed_branches:
        report.add(
            Violation(BASE_BRANCH_NOT_ALLOWED, DENY, f"base 分支 '{base_branch}' 不在允许列表内")
        )
    report.base_sha = payload["base"].get("sha")
    report.head_sha = (payload.get("head") or {}).get("sha")

    # 3) 作者身份
    v, author_id, author_login, role = identity.resolve_author(identities, payload["author"])
    if v is not None:
        report.add(v)
    report.author_id = author_id
    report.author_login = author_login
    report.role = role

    # 作者无法确定时不再继续做归属判定（避免把「未知」当成「有权」）
    if author_id is None or author_login is None or role is None:
        for f in payload["files"]:
            report.checked_paths.append(f.get("path", ""))
        return report.finalize()

    # 4) 文件数量
    # 上限来自**受信任的 policy**；payload 只能把它调低，不能调高。
    policy_limit = (policy.get("limits") or {}).get("max_files_per_change")
    if not _is_int(policy_limit) or policy_limit <= 0:
        policy_limit = DEFAULT_MAX_FILES
    payload_limits = payload.get("limits") or {}
    payload_limit = payload_limits.get("max_files")
    max_files = policy_limit
    if _is_int(payload_limit) and 0 < payload_limit < policy_limit:
        max_files = payload_limit
    if len(payload["files"]) > max_files:
        report.add(
            Violation(TOO_MANY_FILES, DENY, f"变更文件数 {len(payload['files'])} 超过上限 {max_files}")
        )

    protected = [p.rstrip("/") for p in policy.get("protected_paths") or []]
    project_root = (policy.get("project_root") or "projects/").rstrip("/")

    modes: Dict[str, str] = {}
    all_paths: List[str] = []
    for f in payload["files"]:
        p = f["path"]
        all_paths.append(p)
        if isinstance(f.get("mode"), str):
            modes[p] = f["mode"]
        if f.get("status") == "renamed" and isinstance(f.get("previous_path"), str):
            all_paths.append(f["previous_path"])

    # 5) 路径安全（含符号链接 / submodule / 大小写冲突）
    for v in pathcheck.validate_paths(all_paths, modes):
        report.add(v)

    report.checked_paths = list(dict.fromkeys(all_paths))

    # 6) 逐文件范围判定
    touched_protected: Dict[str, bool] = {}
    for f in payload["files"]:
        status = f["status"]
        path = f["path"]
        segments = path.split("/")

        is_protected = any(
            path == prot or path.startswith(prot + "/") for prot in protected
        )
        if is_protected:
            touched_protected[path] = True
            # 权限映射类路径只有 owner 可改。maintainer 若能改 registry/ 或
            # policy/，就等于可以给自己发权限，因此一并禁止。
            permission_surface = path.startswith(("policy/", "registry/"))
            if role == "owner":
                pass
            elif role == "maintainer" and permission_surface:
                report.add(
                    Violation(
                        PROTECTED_PATH,
                        DENY,
                        f"maintainer 不得修改权限映射 '{path}'（防止自我提权）",
                        path,
                    )
                )
            elif role == "maintainer":
                pass
            else:
                report.add(
                    Violation(PROTECTED_PATH, DENY, f"角色 '{role}' 不得修改受保护路径", path)
                )
            continue

        if role == "owner":
            continue

        if role == "maintainer":
            # maintainer 可动项目目录，但必须仍落在 project_root 下
            if not path.startswith(project_root + "/"):
                report.add(
                    Violation(OUTSIDE_ALLOWLIST, DENY, f"'{path}' 不在项目根目录下", path)
                )
            continue

        # contributor
        if status == "removed":
            report.add(
                Violation(DELETION_NOT_ALLOWED, DENY, "贡献者不得删除文件；请提交修改或新增", path)
            )

        if not path.startswith(project_root + "/"):
            report.add(
                Violation(OUTSIDE_ALLOWLIST, DENY, f"'{path}' 不在 '{project_root}/' 下", path)
            )
            continue

        ok, problems, _slug = _project_dir_owner_ok(
            segments, author_login, author_id, registry, project_root
        )
        for v2 in problems:
            if v2.path is None:
                report.add(Violation(v2.code, v2.severity, v2.detail, path))
            else:
                report.add(v2)

        if status == "renamed":
            prev = f["previous_path"]
            if not prev.startswith(project_root + "/"):
                report.add(
                    Violation(RENAME_SOURCE_INVALID, DENY, "重命名来源不在项目根目录下", prev)
                )
            else:
                ok2, problems2, _ = _project_dir_owner_ok(
                    prev.split("/"), author_login, author_id, registry, project_root
                )
                for v2 in problems2:
                    report.add(Violation(v2.code, v2.severity, v2.detail, prev))

    # 7) 策略/登记表改动（contributor 一律拒绝；maintainer 只能动项目目录）
    for v in identity.tamper_checks(touched_protected, role):
        report.add(v)

    # 8) 自引用授权检查
    for v in identity.registry_self_reference(registry, author_id):
        report.add(v)

    return report.finalize()
