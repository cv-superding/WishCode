"""把 PR 的 git 变更转成 validator 的输入 JSON。

**本脚本只读 git 元数据，不执行 PR 中的任何代码。**
它必须从受信任的 base 分支运行（CI 中已如此配置）。

用法：
  python tools/ci/make_payload.py \
      --base-sha <sha> --head-sha <sha> \
      --author-id <int> --author-login <login> \
      --repo-id <int> --owner-id <int> \
      --out change.json

``git diff --raw -z`` 的输出格式（NUL 分隔）：

    :<old_mode> <new_mode> <old_sha> <new_sha> <status>\\0<path>\\0
    重命名时为 :... R100\\0<old_path>\\0<new_path>\\0

这里刻意使用 ``-z``：默认输出会对非 ASCII 与特殊字符做 C 风格转义，
可能把恶意路径"美化"成安全样子。
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path

STATUS_MAP = {
    "A": "added",
    "M": "modified",
    "D": "removed",
    "R": "renamed",
    "C": "copied",
    "T": "modified",  # typechange：mode 会暴露 symlink/submodule
    "U": "modified",  # unmerged
}


class PayloadError(RuntimeError):
    pass


def _git(*args: str) -> bytes:
    proc = subprocess.run(
        ["git", *args],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        check=False,
    )
    if proc.returncode != 0:
        raise PayloadError(
            f"git {' '.join(args)} 失败：{proc.stderr.decode('utf-8', 'replace').strip()}"
        )
    return proc.stdout


def parse_raw_z(raw: bytes) -> list[dict[str, str]]:
    """解析 ``git diff --raw -z`` 输出。"""
    tokens = raw.split(b"\0")
    files: list[dict[str, str]] = []
    i = 0
    while i < len(tokens):
        header = tokens[i]
        if not header:
            i += 1
            continue
        if not header.startswith(b":"):
            raise PayloadError(f"无法解析 diff 头部：{header[:80]!r}")
        try:
            meta = header[1:].decode("utf-8").split(" ")
        except UnicodeDecodeError as exc:
            raise PayloadError(f"diff 头部不是 UTF-8：{exc}") from exc

        if len(meta) < 5:
            raise PayloadError(f"diff 头部字段不足：{meta!r}")

        old_mode, new_mode, _old_sha, _new_sha, status_raw = meta[:5]
        letter = status_raw[:1]
        if letter not in STATUS_MAP:
            raise PayloadError(f"未知 git status：{status_raw!r}")

        i += 1
        if i >= len(tokens):
            raise PayloadError("diff 在路径字段处截断")
        try:
            first_path = tokens[i].decode("utf-8")
        except UnicodeDecodeError as exc:
            raise PayloadError(f"路径不是合法 UTF-8：{exc}") from exc
        if first_path == "":
            raise PayloadError("路径字段为空")
        i += 1

        # git 在重命名/复制时先输出来源路径，再输出目标路径。
        if letter in ("R", "C"):
            if i >= len(tokens):
                raise PayloadError("重命名条目缺少目标路径")
            try:
                second_path = tokens[i].decode("utf-8")
            except UnicodeDecodeError as exc:
                raise PayloadError(f"目标路径不是合法 UTF-8：{exc}") from exc
            if second_path == "":
                raise PayloadError("重命名目标路径为空")
            i += 1
            entry: dict[str, str] = {
                "path": second_path,
                "previous_path": first_path,
                "status": STATUS_MAP[letter],
                "mode": new_mode,
                # 重命名时 mode 也可能变（例如变成 symlink），两个都保留
                "previous_mode": old_mode,
            }
        else:
            entry = {
                "path": first_path,
                "status": STATUS_MAP[letter],
                "mode": new_mode,
            }

        files.append(entry)
    return files


def build_payload(
    repo_id: int,
    owner_id: int,
    base_sha: str,
    head_sha: str,
    branch: str,
    author_id: int,
    author_login: str,
    files: list[dict[str, str]],
) -> dict:
    return {
        "schema_version": 1,
        "repository": {
            "id": repo_id,
            "owner": {"id": owner_id},
        },
        "base": {"branch": branch, "sha": base_sha},
        "head": {"sha": head_sha},
        "author": {"id": author_id, "login": author_login},
        "files": files,
    }


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description="生成 validator 输入 JSON")
    p.add_argument("--base-sha", required=True)
    p.add_argument("--head-sha", required=True)
    p.add_argument("--branch", default="main")
    p.add_argument("--author-id", required=True, type=int)
    p.add_argument("--author-login", required=True)
    p.add_argument("--repo-id", required=True, type=int)
    p.add_argument("--owner-id", required=True, type=int)
    p.add_argument("--out", required=True)
    args = p.parse_args(argv)

    try:
        raw = _git("diff", "--raw", "-z", "--find-renames", f"{args.base_sha}...{args.head_sha}")
        files = parse_raw_z(raw)
        # 仅读取完整 head 树元数据，检测与未修改文件/目录的大小写碰撞和链接。
        tree_raw = _git('ls-tree', '-rz', '--full-tree', args.head_sha)
        entries = []
        for record in tree_raw.split(b'\0'):
            if not record:
                continue
            meta, path = record.split(b'\t', 1)
            mode, kind, oid = meta.decode('ascii').split(' ')
            entries.append({'path': path.decode('utf-8'), 'mode': mode})
        if len(entries) > 20000:
            raise PayloadError('完整树超过元数据检查上限，需人工拆分审查')
    except (PayloadError, ValueError, UnicodeError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2

    payload = build_payload(
        repo_id=args.repo_id,
        owner_id=args.owner_id,
        base_sha=args.base_sha,
        head_sha=args.head_sha,
        branch=args.branch,
        author_id=args.author_id,
        author_login=args.author_login,
        files=files,
    )
    payload['tree_entries'] = entries
    Path(args.out).write_text(
        json.dumps(payload, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
        newline="\n",
    )
    print(f"{len(files)} 个文件 -> {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
