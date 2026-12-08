"""路径安全规则。

这些规则只处理「仓库相对路径」字符串与 git 记录的 mode。不触碰文件系统，
因此可以在无凭据、无 checkout 的环境里独立测试。

判定原则：**路径不可解析即拒绝**，绝不做「猜测性修复」。
"""

from __future__ import annotations

import re
import unicodedata
from typing import Iterable, List, Sequence

from .errors import (
    ABSOLUTE_PATH,
    BACKSLASH,
    CASE_CONFLICT,
    CONTROL_CHAR,
    CURRENT_DIR,
    DRIVE_LETTER,
    EMPTY_PATH,
    EMPTY_SEGMENT,
    FILE_MODE_ANOMALY,
    GIT_DIR,
    HIDDEN_PATH,
    INVISIBLE_CHAR,
    PATH_TOO_LONG,
    PARENT_TRAVERSAL,
    SCRIPT_MIXING,
    SUBMODULE,
    SYMLINK,
    TOO_MANY_SEGMENTS,
    UNC_PATH,
    UNICODE_CONFUSABLE,
    WINDOWS_RESERVED,
    WINDOWS_TRAILING,
    Violation,
    FATAL,
    DENY,
    WARN,
)

MAX_PATH_LEN = 240
MAX_SEGMENTS = 32

# Windows 保留设备名（大小写不敏感，带扩展名同样保留）
WINDOWS_RESERVED_NAMES = frozenset(
    ["con", "prn", "aux", "nul"]
    + [f"com{i}" for i in range(1, 10)]
    + [f"lpt{i}" for i in range(1, 10)]
)

# 零宽、双向控制、BOM 等不可见字符
INVISIBLE_CODEPOINTS = frozenset(
    [0x00AD, 0x034F, 0x061C, 0x115F, 0x1160, 0x17B4, 0x17B5, 0x180E, 0x200B,
     0x200C, 0x200D, 0x200E, 0x200F, 0x202A, 0x202B, 0x202C, 0x202D, 0x202E,
     0x2060, 0x2061, 0x2062, 0x2063, 0x2064, 0x2066, 0x2067, 0x2068, 0x2069,
     0x206A, 0x206B, 0x206C, 0x206D, 0x206E, 0x206F, 0x3164, 0xFEFF, 0xFFA0,
     0x1D173, 0x1D174, 0x1D175, 0x1D176, 0x1D177, 0x1D178, 0x1D179, 0x1D17A]
)

# 常见拉丁/西里尔/希腊同形字映射。目标是把「看起来像 ASCII」的非 ASCII
# 字符折叠回 ASCII，若折叠后与原名不同，说明存在混淆。
_CONFUSABLES = {
    # 西里尔
    "А": "A", "В": "B", "Е": "E", "К": "K", "М": "M",
    "Н": "H", "О": "O", "Р": "P", "С": "C", "Т": "T",
    "Х": "X", "У": "Y", "Ѕ": "S", "І": "I", "Ј": "J",
    "а": "a", "е": "e", "о": "o", "р": "p", "с": "c",
    "у": "y", "х": "x", "ѕ": "s", "і": "i", "ј": "j",
    "ԁ": "d", "һ": "h", "ӏ": "l", "ɡ": "g",
    # 希腊
    "Α": "A", "Β": "B", "Ε": "E", "Ζ": "Z", "Η": "H",
    "Ι": "I", "Κ": "K", "Μ": "M", "Ν": "N", "Ο": "O",
    "Ρ": "P", "Τ": "T", "Υ": "Y", "Χ": "X", "ο": "o",
    "α": "a", "ν": "v", "ρ": "p",
    # 拉丁扩展 / 数字形似
    "ı": "i", "İ": "I", "ø": "o", "Ø": "O", "ł": "l",
    "Ł": "L", "ƀ": "b", "ƙ": "k", "ƥ": "p", "ƹ": "c",
    "ɑ": "a", "ɔ": "c", "ʏ": "Y",
    "٠": "0", "١": "1", "٥": "5", "۰": "0", "۱": "1",
    "０": "0", "１": "1", "Ａ": "A", "ａ": "a",
}

# 视为「类拉丁」的脚本，用于检测单个文件名内混用不同脚本。
# 只把拉丁/西里尔/希腊放在一起比较：这三者字形高度相似，混用才构成混淆风险。
# CJK 与拉丁混排（如「说明.md」）是中文项目的正常写法，不应误报。
_LATIN_LIKE = {"LATIN", "CYRILLIC", "GREEK"}

# 允许出现的点文件/点目录：git 元文件与 GitHub 约定的 .github。
# `.github` 的写权限由 changecheck 按角色控制（受保护路径），
# 这里只负责「路径本身是否可疑」。
_ALLOWED_GIT_FILES = frozenset({".gitignore", ".gitattributes", ".gitmodules"})
_ALLOWED_DOT_DIRS = frozenset({".github"})

_DRIVE_RE = re.compile(r"^[A-Za-z]:")
_CONTROL_RE = re.compile(r"[\x00-\x1f\x7f]")


def _script_of(ch: str) -> str | None:
    try:
        name = unicodedata.name(ch)
    except ValueError:
        return None
    head = name.split(" ", 1)[0]
    if head in {"CJK", "HIRAGANA", "KATAKANA", "HANGUL"}:
        return "CJK"
    return head


def fold_confusables(text: str) -> str:
    return "".join(_CONFUSABLES.get(ch, ch) for ch in text)


def has_invisible(text: str) -> bool:
    return any(ord(ch) in INVISIBLE_CODEPOINTS for ch in text)


def has_confusable(text: str) -> bool:
    """存在非 ASCII 字符但其折叠结果包含 ASCII —— 视为同形混淆。"""
    for ch in text:
        if ord(ch) < 128:
            continue
        folded = _CONFUSABLES.get(ch)
        if folded and folded.isascii():
            return True
    return False


def has_script_mixing(text: str) -> bool:
    """同一路径段内混用拉丁/西里尔/希腊等字形相近的脚本。

    只在字母部分判定，扩展名先剥离——``说明.md`` 这类 CJK + ASCII 扩展名
    是正常的，不应误报。
    """
    stem = text.rsplit(".", 1)[0] if "." in text else text
    scripts = set()
    for ch in stem:
        if not ch.isalpha():
            continue
        s = _script_of(ch)
        if s in _LATIN_LIKE:
            scripts.add(s)
    return len(scripts) > 1


def normalize_key(path: str) -> str:
    """大小写折叠 + 同形折叠，用于冲突检测。"""
    folded = unicodedata.normalize("NFC", fold_confusables(path))
    return folded.casefold()


def validate_path(path: str) -> List[Violation]:
    """校验单个仓库相对路径，返回违规列表。"""
    out: List[Violation] = []

    def bad(code: str, detail: str, severity: str = FATAL) -> None:
        out.append(Violation(code=code, severity=severity, detail=detail, path=path))

    if not isinstance(path, str) or path == "":
        bad(EMPTY_PATH, "路径为空")
        return out

    if len(path) > MAX_PATH_LEN:
        bad(PATH_TOO_LONG, f"路径长度 {len(path)} 超过 {MAX_PATH_LEN}")

    if _CONTROL_RE.search(path):
        bad(CONTROL_CHAR, "路径包含控制字符")

    if has_invisible(path):
        bad(INVISIBLE_CHAR, "路径包含零宽/双向控制等不可见字符")

    if "\\" in path:
        bad(BACKSLASH, "路径包含反斜杠；仓库内只允许正斜杠")

    if path.startswith("/"):
        bad(ABSOLUTE_PATH, "路径为绝对路径")

    if _DRIVE_RE.match(path):
        bad(DRIVE_LETTER, "路径含 Windows 盘符")

    if path.startswith("//") or path.startswith("\\\\"):
        bad(UNC_PATH, "路径为 UNC 形式")

    segments = path.split("/")
    if len(segments) > MAX_SEGMENTS:
        bad(TOO_MANY_SEGMENTS, f"路径层级 {len(segments)} 超过 {MAX_SEGMENTS}")

    for seg in segments:
        if seg == "":
            bad(EMPTY_SEGMENT, "存在空路径段（重复斜杠或首尾斜杠）")
            continue
        if seg == ".":
            bad(CURRENT_DIR, "存在当前目录段 '.'")
            continue
        if seg == "..":
            bad(PARENT_TRAVERSAL, "存在父目录穿越 '..'")
            continue
        # `.git` 与 `.gitmodules` 永远不允许出现（会改变仓库解析语义）。
        # `.github` 不在这里判定：它属于基础设施受保护路径，由 changecheck
        # 按角色决定，否则所有者自己也无法通过门禁。
        if seg == ".git" or seg == ".gitmodules":
            bad(GIT_DIR, f"路径段 '{seg}' 属于 git 保留区")
        elif (
            seg.startswith(".git")
            and seg not in _ALLOWED_GIT_FILES
            and seg not in _ALLOWED_DOT_DIRS
        ):
            bad(GIT_DIR, f"路径段 '{seg}' 属于 git 保留区")

        # 拒绝 ADS（name:stream）、Windows 非法字符和设备上标别名。
        if any(ch in seg for ch in '<>:"|?*') or re.match(r"(?i)^(?:com|lpt)[¹²³](?:\.|$)", seg):
            bad(WINDOWS_RESERVED, f"路径段 '{seg}' 含 Windows 非法字符/设备别名")
        # Windows 语义：尾部点与空格会被静默剥离，可被用于绕过
        if seg.endswith(".") or seg.endswith(" "):
            bad(WINDOWS_TRAILING, f"路径段 '{seg}' 以点或空格结尾")

        stem = seg.split(".", 1)[0].strip().lower()
        if stem in WINDOWS_RESERVED_NAMES:
            bad(WINDOWS_RESERVED, f"路径段 '{seg}' 命中 Windows 保留设备名")

        if (
            seg.startswith(".")
            and seg not in (".gitignore", ".gitattributes")
            and seg not in _ALLOWED_DOT_DIRS
        ):
            bad(HIDDEN_PATH, f"路径段 '{seg}' 是隐藏文件/目录", severity=DENY)

        if has_confusable(seg):
            bad(UNICODE_CONFUSABLE, f"路径段 '{seg}' 含同形混淆字符")

        if has_script_mixing(seg):
            bad(SCRIPT_MIXING, f"路径段 '{seg}' 混用多种文字脚本", severity=DENY)

    return out


def detect_case_conflicts(paths: Sequence[str]) -> List[Violation]:
    """检测大小写/同形折叠后重复的路径。"""
    seen: dict[str, str] = {}
    out: List[Violation] = []
    for p in paths:
        key = normalize_key(p)
        if key in seen and seen[key] != p:
            out.append(
                Violation(
                    code=CASE_CONFLICT,
                    severity=FATAL,
                    detail=f"'{p}' 与 '{seen[key]}' 在大小写/同形折叠后冲突",
                    path=p,
                )
            )
        else:
            seen.setdefault(key, p)
    return out


def validate_git_mode(path: str, mode: str | None) -> List[Violation]:
    """校验 git 记录的 file mode。

    git 中 120000 = 符号链接，160000 = gitlink（submodule）。
    这两种在公开 PR 中一律拒绝：符号链接可逃出目录边界，submodule 可指向
    任意外部仓库。
    """
    out: List[Violation] = []
    if mode is None:
        return out
    mode = str(mode)
    if mode == "120000":
        out.append(Violation(SYMLINK, FATAL, "符号链接被禁止", path))
    elif mode == "160000":
        out.append(Violation(SUBMODULE, FATAL, "submodule/gitlink 被禁止", path))
    elif mode not in {"100644", "100755", "040000", "0", "000000", "100664"}:
        out.append(Violation(FILE_MODE_ANOMALY, FATAL, f"未知 file mode {mode}", path))
    return out


def validate_paths(
    paths: Iterable[str],
    modes: dict[str, str] | None = None,
) -> List[Violation]:
    """批量校验；含跨路径的大小写冲突检测。"""
    paths = list(paths)
    out: List[Violation] = []
    for p in paths:
        out.extend(validate_path(p))
        if modes is not None:
            out.extend(validate_git_mode(p, modes.get(p)))
    out.extend(detect_case_conflicts(paths))
    return out
