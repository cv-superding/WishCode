"""项目骨架生成器。

设计要点：
* 复用 ``tools.validator`` 的 login/slug/路径规则，不另写一套。
* 目标路径必须落在 ``projects/<login>/<slug>/`` 下；生成前重新校验一次。
* 不覆盖或删除已存在的目录，``--force`` 同样拒绝，避免误伤。
* 不做任何网络请求、不执行模板内容。
"""

from __future__ import annotations

import argparse
import json
import re
import shutil
import sys
from pathlib import Path

# 支持 `python tools/scaffold.py` 直接运行（此时 sys.path[0] 是 tools/，
# 需要把仓库根加进来才能 import tools.validator）。
_REPO_ROOT = Path(__file__).resolve().parent.parent
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

from tools.validator import pathcheck  # noqa: E402
from tools.validator.identity import valid_login, valid_slug  # noqa: E402

REPO_ROOT = Path(__file__).resolve().parent.parent
TEMPLATES = REPO_ROOT / "templates"

SUPPORTED_PLATFORMS = ("python", "go", "web")

# 模板中的占位符 -> 允许的替换来源
_PLACEHOLDER_RE = re.compile(r"\{\{([A-Z_]+)\}\}")

# 需要替换内容的文本文件后缀
_TEXT_SUFFIXES = {
    ".md", ".py", ".go", ".js", ".mjs", ".ts", ".json", ".txt",
    ".html", ".css", ".sh", ".bat", ".mod", ".yml", ".yaml",
}


class ScaffoldError(RuntimeError):
    pass


def _render(text: str, values: dict[str, str], where: str) -> str:
    def sub(match: re.Match[str]) -> str:
        key = match.group(1)
        if key not in values:
            raise ScaffoldError(f"{where}: 未知占位符 {{{{{key}}}}}")
        return values[key]

    return _PLACEHOLDER_RE.sub(sub, text)


def _validate_target(rel: str) -> None:
    problems = pathcheck.validate_path(rel)
    if problems:
        detail = "; ".join(f"{p.code}: {p.detail}" for p in problems)
        raise ScaffoldError(f"目标路径不安全：{rel} ({detail})")


def build_values(login: str, slug: str, platform: str, description: str) -> dict[str, str]:
    if not valid_login(login):
        raise ScaffoldError(f"非法 login: {login!r}")
    if not valid_slug(slug):
        raise ScaffoldError(f"非法 slug: {slug!r}")
    if platform not in SUPPORTED_PLATFORMS:
        raise ScaffoldError(f"不支持的平台: {platform!r}（可选 {', '.join(SUPPORTED_PLATFORMS)}）")
    if "\n" in description or "\r" in description:
        raise ScaffoldError("描述不能包含换行")

    return {
        "PROJECT_SLUG": slug,
        "PROJECT_DESCRIPTION": description or "（尚未填写描述）",
        "PLATFORM": platform,
        "OWNER_LOGIN": login,
        "OWNER_ID": "0",  # 由调用方覆盖
        "MODULE_PATH": f"github.com/cv-superding/WishCode/projects/{login}/{slug}",
    }


def scaffold(
    login: str,
    slug: str,
    platform: str,
    owner_id: int,
    description: str = "",
    repo_root: Path = REPO_ROOT,
    force: bool = False,
) -> Path:
    """在 ``repo_root/projects/<login>/<slug>`` 生成项目骨架并返回路径。"""
    # bool 是 int 的子类，必须显式排除，否则 True 会被当作 1
    if not isinstance(owner_id, int) or isinstance(owner_id, bool) or owner_id <= 0:
        raise ScaffoldError("owner_id 必须是正整数")

    rel_dir = f"projects/{login}/{slug}"
    _validate_target(rel_dir)

    values = build_values(login, slug, platform, description)
    values["OWNER_ID"] = str(owner_id)

    target = (repo_root / "projects" / login / slug).absolute()
    for ancestor in [target, *target.parents]:
        if ancestor.exists() and (ancestor.is_symlink() or getattr(ancestor.lstat(), 'st_file_attributes', 0) & 0x400):
            raise ScaffoldError('目标祖先含链接/reparse point，拒绝生成')
    projects_root = (repo_root / "projects").absolute()
    # 二次防线：即使路径校验被绕过，也必须在 projects/ 之内
    if projects_root not in target.parents:
        raise ScaffoldError(f"目标目录逃出 projects/: {target}")

    if target.exists() or force:
        raise ScaffoldError(f'不覆盖既有目录；--force 已禁用：{target}')

    platform_dir = TEMPLATES / platform
    if not platform_dir.is_dir():
        raise ScaffoldError(f"缺少模板目录：{platform_dir}")

    _copy_tree(TEMPLATES / "_shared", target, values)
    _copy_tree(platform_dir, target, values)
    return target


def _copy_tree(src: Path, dst: Path, values: dict[str, str]) -> None:
    for path in sorted(src.rglob("*")):
        rel = path.relative_to(src).as_posix()
        _validate_target(rel)
        out = dst / rel
        if path.is_dir():
            out.mkdir(parents=True, exist_ok=True)
            continue
        out.parent.mkdir(parents=True, exist_ok=True)
        if path.suffix.lower() in _TEXT_SUFFIXES:
            text = path.read_text(encoding="utf-8")
            out.write_text(_render(text, values, rel), encoding="utf-8", newline="\n")
        else:
            shutil.copyfile(path, out)


def register_project(
    registry_path: Path, login: str, owner_id: int, slug: str, platform: str
) -> None:
    """把项目写入 registry/projects.json。调用方必须已确认权限。"""
    data = json.loads(registry_path.read_text(encoding="utf-8"))
    projects = data.setdefault("projects", [])
    for p in projects:
        if p.get("owner_id") == owner_id and p.get("slug") == slug:
            raise ScaffoldError("项目已登记")
    projects.append(
        {"owner_id": owner_id, "login": login, "slug": slug, "platform": platform,
         "directory": f'projects/{login}/{slug}', "collaboration_enabled": False, "collaborators": []}
    )
    projects.sort(key=lambda p: (p.get("login", ""), p.get("slug", "")))
    registry_path.write_text(
        json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n"
    )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="wishcode-scaffold", description="生成 WishCode 项目骨架（离线、无凭据）"
    )
    parser.add_argument("--login", required=True, help="项目所有者 GitHub login")
    parser.add_argument("--slug", required=True, help="项目 slug（小写字母数字连字符）")
    parser.add_argument("--platform", required=True, choices=SUPPORTED_PLATFORMS)
    parser.add_argument("--owner-id", required=True, type=int, help="所有者 immutable user ID")
    parser.add_argument("--description", default="", help="一句话描述")
    parser.add_argument("--repo-root", default=str(REPO_ROOT))
    parser.add_argument("--register", action="store_true", help="同时写入 registry/projects.json")
    parser.add_argument("--force", action="store_true", help="已禁用：不会覆盖或删除已有目录")
    args = parser.parse_args(argv)

    root = Path(args.repo_root).resolve()
    try:
        target = scaffold(
            login=args.login,
            slug=args.slug,
            platform=args.platform,
            owner_id=args.owner_id,
            description=args.description,
            repo_root=root,
            force=args.force,
        )
        if args.register:
            register_project(
                root / "registry" / "projects.json",
                args.login,
                args.owner_id,
                args.slug,
                args.platform,
            )
    except ScaffoldError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2

    print(target)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
