"""命令行入口：wishcode-validate。

用法：
  python -m tools.validator.cli --input change.json
  python -m tools.validator.cli --input change.json --repo-root .
  python -m tools.validator.cli --self-check

退出码：
  0  通过（ACCEPT）
  1  拒绝（REJECT）
  2  用法错误 / 输入无法读取 / 策略文件损坏

注意：策略与身份文件必须来自**受信任的 base 分支**。CI 中请先 checkout
base 到独立目录，再用 ``--repo-root`` 指向它，而不是使用 PR 提供的副本。
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any, Dict

from .changecheck import evaluate
from .errors import Report, Violation, FATAL, SCHEMA_INVALID

EXIT_ACCEPT = 0
EXIT_REJECT = 1
EXIT_USAGE = 2

MAX_INPUT_BYTES = 4 * 1024 * 1024


class TrustError(RuntimeError):
    pass


def _load_json(path: Path, label: str) -> Dict[str, Any]:
    try:
        raw = path.read_bytes()
    except OSError as exc:
        raise TrustError(f"无法读取 {label} ({path}): {exc}") from exc
    if len(raw) > MAX_INPUT_BYTES:
        raise TrustError(f"{label} 超过 {MAX_INPUT_BYTES} 字节上限")
    try:
        data = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise TrustError(f"{label} 不是合法 UTF-8 JSON: {exc}") from exc
    if not isinstance(data, dict):
        raise TrustError(f"{label} 顶层必须是 JSON 对象")
    return data


def load_trusted(repo_root: Path) -> tuple[Dict[str, Any], Dict[str, Any], Dict[str, Any]]:
    """从受信任根目录加载三份策略文件。"""
    policy = _load_json(repo_root / "policy" / "repo.json", "policy/repo.json")
    identities = _load_json(repo_root / "policy" / "identities.json", "policy/identities.json")
    registry = _load_json(repo_root / "registry" / "projects.json", "registry/projects.json")
    return policy, identities, registry


def self_check(repo_root: Path) -> Report:
    """校验策略文件自身的完整性与一致性。"""
    report = Report()
    try:
        policy, identities, registry = load_trusted(repo_root)
    except TrustError as exc:
        report.add(Violation(SCHEMA_INVALID, FATAL, str(exc)))
        return report.finalize()

    if policy.get("schema_version") != 1:
        report.add(Violation(SCHEMA_INVALID, FATAL, "policy/repo.json schema_version 必须为 1"))
    if identities.get("schema_version") != 1:
        report.add(Violation(SCHEMA_INVALID, FATAL, "policy/identities.json schema_version 必须为 1"))
    if registry.get("schema_version") != 1:
        report.add(Violation(SCHEMA_INVALID, FATAL, "registry/projects.json schema_version 必须为 1"))

    repo = policy.get("repository") or {}
    if type(repo.get("immutable_id")) is not int or repo['immutable_id'] <= 0:
        report.add(Violation(SCHEMA_INVALID, FATAL, "repository.immutable_id 缺失"))
    if type((repo.get("owner") or {}).get("immutable_id")) is not int or repo['owner']['immutable_id'] <= 0:
        report.add(Violation(SCHEMA_INVALID, FATAL, "repository.owner.immutable_id 缺失"))

    seen_ids: set[int] = set()
    seen_logins: set[str] = set()
    for entry in (identities.get("users") or []) + (identities.get("trusted_collaborators") or []):
        uid = entry.get("id")
        login = entry.get("login")
        if type(uid) is not int or uid <= 0:
            report.add(Violation(SCHEMA_INVALID, FATAL, f"身份条目 id 非法: {entry!r}"))
            continue
        if uid in seen_ids:
            report.add(Violation(SCHEMA_INVALID, FATAL, f"身份 id {uid} 重复"))
        seen_ids.add(uid)
        if not isinstance(login, str):
            report.add(Violation(SCHEMA_INVALID, FATAL, f"身份 id {uid} 缺少 login"))
            continue
        key = login.casefold()
        if key in seen_logins:
            report.add(Violation(SCHEMA_INVALID, FATAL, f"login '{login}' 重复（大小写不敏感）"))
        seen_logins.add(key)

    seen_slugs: set[tuple[int, str]] = set()
    for proj in registry.get("projects") or []:
        slug = proj.get("slug")
        if not isinstance(slug, str) or not slug:
            report.add(Violation(SCHEMA_INVALID, FATAL, f"项目条目缺少 slug: {proj!r}"))
            continue
        if type(proj.get('owner_id')) is not int or proj['owner_id'] <= 0:
            report.add(Violation(SCHEMA_INVALID, FATAL, '项目 owner_id 必须为正整数'))
            continue
        directory = proj.get('directory')
        from .pathcheck import validate_path
        if not isinstance(directory, str) or len(directory.split('/')) != 3 or directory.split('/')[0] != 'projects' or directory.split('/')[2] != slug or validate_path(directory):
            report.add(Violation(SCHEMA_INVALID, FATAL, '项目必须有受信固定 directory'))
        project_id = (proj.get('owner_id'), slug)
        if project_id in seen_slugs:
            report.add(Violation(SCHEMA_INVALID, FATAL, f"项目 owner/slug '{project_id}' 重复"))
        seen_slugs.add(project_id)
        if not isinstance(proj.get("owner_id"), int):
            report.add(Violation(SCHEMA_INVALID, FATAL, f"项目 '{slug}' 缺少 owner_id"))
        elif proj["owner_id"] not in seen_ids:
            report.add(
                Violation(
                    SCHEMA_INVALID,
                    FATAL,
                    f"项目 '{slug}' 的 owner_id {proj['owner_id']} 不在身份映射中",
                )
            )

    report.checked_paths = [
        "policy/repo.json",
        "policy/identities.json",
        "registry/projects.json",
    ]
    return report.finalize()


def _emit(report: Report, as_json: bool) -> None:
    if as_json:
        json.dump(report.as_dict(), sys.stdout, ensure_ascii=False, indent=2)
        sys.stdout.write("\n")
        return
    print(f"decision: {report.decision}")
    print(f"author:   {report.author_login} (id={report.author_id}, role={report.role})")
    print(f"repo id:  {report.repo_id}")
    if not report.violations:
        print("violations: none")
    else:
        for v in report.violations:
            where = f" [{v.path}]" if v.path else ""
            print(f"  - {v.severity.upper()} {v.code}{where}: {v.detail}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="wishcode-validate",
        description="WishCode 无凭据静态安全验证器（只读、离线、失败关闭）",
    )
    parser.add_argument("--input", "-i", help="变更描述 JSON 路径")
    parser.add_argument(
        "--repo-root",
        default=".",
        help="受信任的策略根目录（必须来自 base 分支，默认当前目录）",
    )
    parser.add_argument("--json", action="store_true", help="以 JSON 输出")
    parser.add_argument("--self-check", action="store_true", help="只校验策略文件自身")
    args = parser.parse_args(argv)

    root = Path(args.repo_root).resolve()

    if args.self_check:
        report = self_check(root)
        _emit(report, args.json)
        return EXIT_ACCEPT if report.decision == "ACCEPT" else EXIT_REJECT

    if not args.input:
        parser.error("需要 --input 或 --self-check")

    try:
        payload = _load_json(Path(args.input), "变更描述")
        policy, identities, registry = load_trusted(root)
    except TrustError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return EXIT_USAGE

    report = evaluate(payload, policy, identities, registry)
    _emit(report, args.json)
    return EXIT_ACCEPT if report.decision == "ACCEPT" else EXIT_REJECT


if __name__ == "__main__":
    raise SystemExit(main())
