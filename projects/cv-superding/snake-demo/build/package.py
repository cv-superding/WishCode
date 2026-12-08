#!/usr/bin/env python3
"""仅用标准库制作源码 ZIP 和 SHA256；此源文件当前未执行。"""

import hashlib
import os
from pathlib import Path, PurePosixPath
import stat
import sys
import zipfile

VERSION = "1.0.0"
TOP_LEVEL = "snake-demo-v" + VERSION
ARCHIVE_NAME = TOP_LEVEL + "-source.zip"
FILES = (
    "README.md", "CHANGELOG.md", "LICENSE", "MANUAL_TESTS.md", "REVIEW.md",
    "src/index.html", "src/styles.css", "src/game.js", "src/app.js",
    "build/package.py", "build/package.bat", "build/package.sh",
)
MAX_FILE_BYTES = 2 * 1024 * 1024
MAX_TOTAL_BYTES = 8 * 1024 * 1024
REPARSE_POINT = getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 0x400)


def inspect_path(path, directory=False):
    """不跟随链接；Windows junction 等重解析点一并拒绝。"""
    info = path.lstat()
    if stat.S_ISLNK(info.st_mode) or getattr(info, "st_file_attributes", 0) & REPARSE_POINT:
        raise ValueError("拒绝链接或重解析点：" + str(path))
    if directory:
        if not stat.S_ISDIR(info.st_mode):
            raise ValueError("预期为目录：" + str(path))
    else:
        if not stat.S_ISREG(info.st_mode):
            raise ValueError("预期为普通文件：" + str(path))
        if info.st_nlink != 1:
            raise ValueError("拒绝多重硬链接源文件：" + str(path))
    return info


def source_path(root, name):
    if not isinstance(name, str) or not name or "\\" in name:
        raise ValueError("清单必须是非空的正斜杠相对路径")
    # 先检查原始分段，避免 PurePosixPath 折叠点路径或重复分隔符后漏检。
    parts = name.split("/")
    if any(part in ("", ".", "..") or ":" in part or chr(0) in part for part in parts):
        raise ValueError("清单包含不安全路径：" + name)
    relative = PurePosixPath(name)
    if relative.is_absolute():
        raise ValueError("清单不允许绝对路径：" + name)
    target = root
    for part in relative.parts[:-1]:
        target = target / part
        inspect_path(target, directory=True)
    target = target / relative.name
    inspect_path(target)
    if not target.resolve(strict=True).is_relative_to(root):
        raise ValueError("源文件越界：" + name)
    return target


def read_source(root, name):
    target = source_path(root, name)
    before = inspect_path(target)
    if before.st_size > MAX_FILE_BYTES:
        raise ValueError("源文件过大：" + name)
    # O_NOFOLLOW 在支持的平台阻止末级符号链接；这不是并发恶意目录的安全沙箱。
    descriptor = os.open(target, os.O_RDONLY | getattr(os, "O_BINARY", 0) | getattr(os, "O_NOFOLLOW", 0))
    with os.fdopen(descriptor, "rb") as stream:
        opened = os.fstat(stream.fileno())
        if not stat.S_ISREG(opened.st_mode) or opened.st_nlink != 1:
            raise ValueError("打开的文件类型不安全：" + name)
        if (opened.st_dev, opened.st_ino) != (before.st_dev, before.st_ino):
            raise ValueError("源文件在读取前发生变化：" + name)
        data = stream.read(MAX_FILE_BYTES + 1)
        after = os.fstat(stream.fileno())
    if len(data) > MAX_FILE_BYTES or opened.st_size != after.st_size or opened.st_mtime_ns != after.st_mtime_ns:
        raise ValueError("源文件过大或在读取中发生变化：" + name)
    # 重新检查路径；正式使用时仍必须确保目录不受其他写入者控制。
    source_path(root, name)
    return data


def main():
    if sys.version_info < (3, 10):
        raise RuntimeError("打包需要 Python 3.10 或更高版本；玩游戏不需要 Python。")
    script = Path(os.path.abspath(__file__))
    lexical_root = script.parent.parent
    inspect_path(lexical_root, directory=True)
    inspect_path(script.parent, directory=True)
    inspect_path(script)
    root = lexical_root.resolve(strict=True)
    inspect_path(root, directory=True)
    payloads = [(name, read_source(root, name)) for name in FILES]
    if sum(len(data) for _, data in payloads) > MAX_TOTAL_BYTES:
        raise ValueError("源码总大小超出限制")
    destination = root / "dist"
    if not os.path.lexists(destination):
        destination.mkdir()
    inspect_path(destination, directory=True)
    if not destination.resolve(strict=True).is_relative_to(root):
        raise ValueError("输出目录越界")
    archive = destination / ARCHIVE_NAME
    checksum = destination / (ARCHIVE_NAME + ".sha256")
    if os.path.lexists(archive) or os.path.lexists(checksum):
        raise FileExistsError("拒绝覆盖已有 ZIP 或 SHA256，请先自行保管旧文件。")
    # 独占创建；任何失败均不自动删除，部分产物必须人工识别为不可发布。
    with archive.open("xb") as raw:
        with zipfile.ZipFile(raw, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=9) as package:
            for name, data in payloads:
                entry = zipfile.ZipInfo(TOP_LEVEL + "/" + name, date_time=(1980, 1, 1, 0, 0, 0))
                entry.create_system = 3
                entry.external_attr = (stat.S_IFREG | 0o644) << 16
                entry.compress_type = zipfile.ZIP_DEFLATED
                package.writestr(entry, data)
    inspect_path(archive)
    digest = hashlib.sha256()
    with archive.open("rb") as stream:
        for chunk in iter(lambda: stream.read(65536), b""):
            digest.update(chunk)
    with checksum.open("x", encoding="ascii", newline="\n") as stream:
        stream.write(digest.hexdigest() + "  " + ARCHIVE_NAME + "\n")
    print("已生成源码 ZIP（不是 exe）：" + str(archive))
    print("已生成 SHA256：" + str(checksum))
    print("打包成功不等于游戏运行验证通过；发布前需取得授权并独立验收。")


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, RuntimeError, zipfile.BadZipFile) as error:
        print("打包失败：" + str(error), file=sys.stderr)
        print("可能留下不完整产物；请勿发布。脚本不会自动删除或覆盖文件。", file=sys.stderr)
        sys.exit(1)
