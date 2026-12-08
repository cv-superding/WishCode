"""固定 SHA 单项目 tree/blob 取回与无执行源码 ZIP；不 clone、不下载全仓库归档。"""
from __future__ import annotations

import base64
import hashlib
import io
import json
import re
import subprocess
import zipfile
from pathlib import Path

from .control import Denied, REPO_ID, SHA
from .validator.pathcheck import validate_path, detect_case_conflicts

MAX_FILES = 500
MAX_FILE = 2 * 1024 * 1024
MAX_TOTAL = 16 * 1024 * 1024
EXCLUDED = {".git", ".github", ".env", ".venv", "venv", "node_modules", "__pycache__",
            ".cache", "cache", "logs", "dist", "target", "vendor", "credentials.json",
            "id_rsa", "id_ed25519", ".npmrc", ".pypirc", ".aws", ".ssh"}
SENSITIVE = re.compile(rb"(?i)(-----BEGIN [A-Z ]*PRIVATE KEY-----|gh[pousr]_[A-Za-z0-9]{20,}|github_pat_[A-Za-z0-9_]{20,}|AKIA[0-9A-Z]{16}|(?:password|api_key|secret|token)\s*[:=]\s*[\"']?[A-Za-z0-9_+/=-]{16,})")


class GitHub:
    def __init__(self):
        self.name = "cv-superding/WishCode"

    def api(self, endpoint):
        result = subprocess.run(["gh", "api", "--hostname", "github.com", endpoint],
                                cwd=Path(__file__).resolve().parent.parent,
                                capture_output=True, check=False, timeout=60)
        if result.returncode:
            raise Denied("GitHub API 失败；禁止把缺失证据视为成功")
        if len(result.stdout) > 8 * 1024 * 1024:
            raise Denied("API 响应超过上限")
        try:
            return json.loads(result.stdout)
        except ValueError as exc:
            raise Denied("API 响应不是 JSON") from exc

    def verify(self):
        repo = self.api(f"repositories/{REPO_ID}")
        if repo.get("id") != REPO_ID or repo.get("owner", {}).get("id") != 105969686:
            raise Denied("仓库 immutable ID/owner 不匹配")
        name = repo.get("full_name", "")
        if not re.fullmatch(r"[A-Za-z0-9-]+/[A-Za-z0-9_.-]+", name):
            raise Denied("API 仓库名非法")
        self.name = name
        return repo

    def get(self, resource):
        return self.api(f"repos/{self.name}/{resource}")


def safe_directory(directory):
    if not re.fullmatch(r"projects/[A-Za-z0-9-]{1,39}/[a-z0-9-]{2,40}", directory) or validate_path(directory):
        raise Denied("项目目录非法")


def tree(api, sha):
    data = api.get(f"git/trees/{sha}")
    if data.get("truncated") or data.get("sha") != sha or not isinstance(data.get("tree"), list):
        raise Denied("tree 不完整或 SHA 不匹配")
    return data["tree"]


def fetch_project(api, sha, directory):
    """只请求目标目录的树与 blob；根树仅目录元数据，不取其他客户内容。"""
    if not isinstance(sha, str) or not SHA.fullmatch(sha):
        raise Denied("必须指定完整不可变 commit SHA")
    safe_directory(directory)
    api.verify()
    commit = api.get(f"git/commits/{sha}")
    if commit.get("sha") != sha or not SHA.fullmatch(commit.get("tree", {}).get("sha", "")):
        raise Denied("commit SHA 不匹配")
    cursor = commit["tree"]["sha"]
    for segment in directory.split("/"):
        entries = tree(api, cursor)
        matching = [e for e in entries if e.get("path") == segment]
        if len(matching) != 1 or matching[0].get("mode") != "040000" or matching[0].get("type") != "tree":
            raise Denied("目标项目目录不存在或不是普通 tree")
        cursor = matching[0]["sha"]
    files, total, visited = {}, 0, 0

    def walk(tree_sha, prefix="", depth=0):
        nonlocal total, visited
        if depth > 28:
            raise Denied("目录过深")
        for entry in tree(api, tree_sha):
            visited += 1
            if visited > MAX_FILES * 2:
                raise Denied("项目树条目过多")
            name = entry.get("path")
            if not isinstance(name, str) or "/" in name or validate_path(name):
                raise Denied("tree 路径非法/隐藏文件；禁止链接/归档路径绕过")
            path = prefix + name
            if path in files:
                raise Denied("重复 tree 路径")
            if entry.get("type") == "tree" and entry.get("mode") == "040000":
                walk(entry["sha"], path+"/", depth+1)
            elif entry.get("type") == "blob" and entry.get("mode") in {"100644", "100755"}:
                size = entry.get("size")
                if type(size) is not int or not 0 <= size <= MAX_FILE or total+size > MAX_TOTAL or len(files) >= MAX_FILES:
                    raise Denied("单文件/总大小/文件数超限")
                blob = api.get(f"git/blobs/{entry['sha']}")
                if blob.get("encoding") != "base64" or blob.get("sha") != entry["sha"] or blob.get("size") != size:
                    raise Denied("blob 元数据不匹配")
                try:
                    content = base64.b64decode("".join(blob["content"].split()), validate=True)
                except (ValueError, KeyError) as exc:
                    raise Denied("blob 编码错误") from exc
                digest = hashlib.sha1(f"blob {len(content)}\0".encode()+content).hexdigest()
                if len(content) != size or digest != entry["sha"]:
                    raise Denied("blob 内容 SHA 不匹配")
                files[path] = content
                total += size
            else:
                raise Denied("拒绝 symlink/submodule/未知 mode")
    walk(cursor)
    all_paths = {part for path in files for part in ['/'.join(path.split('/')[:i]) for i in range(1, len(path.split('/'))+1)]}
    if detect_case_conflicts(sorted(all_paths)):
        raise Denied("大小写/Unicode 路径冲突")
    return files


def excluded(path):
    parts = [p.casefold() for p in path.split("/")]
    return any(p in EXCLUDED or p.startswith(".env") for p in parts) or parts[-1].endswith(
        (".pem", ".key", ".pfx", ".p12", ".log", ".tmp", ".pyc", ".zip", ".exe", ".dll"))


def source_zip(files, owner_id, slug, version, sha):
    from .control import project_key
    project_key(owner_id, slug)
    if not re.fullmatch(r"[0-9]+\.[0-9]+\.[0-9]+", version) or not SHA.fullmatch(sha):
        raise Denied("版本必须为 x.y.z，SHA 必须完整")
    if len(files) > MAX_FILES or sum(len(v) for v in files.values()) > MAX_TOTAL:
        raise Denied("打包超过上限")
    selected = {}
    for path, content in files.items():
        if validate_path(path) or detect_case_conflicts([*selected, path]) or len(content) > MAX_FILE:
            raise Denied("打包路径/大小不合法")
        if excluded(path):
            continue
        if SENSITIVE.search(content):
            raise Denied(f"疑似秘密，拒绝打包：{path}；模式扫描不是完整秘密审核")
        selected[path] = content
    if not selected.get("README.md") or not any(p.startswith("build/") or p in {"build.sh", "build.bat"} for p in selected):
        raise Denied("项目 ZIP 必须自含 README 与独立构建入口")
    name = f"{owner_id}-{slug}-{version}"
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
        for path in sorted(selected):
            info = zipfile.ZipInfo(f"{name}/{path}", (2020, 1, 1, 0, 0, 0))
            info.external_attr = 0o100644 << 16
            info.compress_type = zipfile.ZIP_DEFLATED
            archive.writestr(info, selected[path])
    data = buffer.getvalue()
    return {"tag": name, "name": name+"-source.zip", "sha": sha,
            "sha256": hashlib.sha256(data).hexdigest(), "data": data,
            "kind": "source", "runtime_verified": False}


def restore(files, destination):
    """调用者须持项目锁；只向全新目录落盘，永不覆盖既存项目/链接。"""
    root = Path(destination).absolute()
    for parent in [root, *root.parents]:
        if parent.exists() and (parent.is_symlink() or getattr(parent.lstat(), "st_file_attributes", 0) & 0x400):
            raise Denied("取回目标包含链接/reparse point")
    if root.exists():
        raise Denied("恢复必须使用新目录")
    root.mkdir(mode=0o700)
    try:
        for path, content in files.items():
            if validate_path(path) or excluded(path):
                raise Denied("恢复文件路径非法或含秘密/依赖/缓存目录")
            target = root / path
            target.parent.mkdir(parents=True, exist_ok=True)
            with target.open("xb") as output:
                output.write(content)
    except BaseException:
        # 不用自动 rmtree 掩盖部分恢复；保留供可信运营者检查。
        raise
