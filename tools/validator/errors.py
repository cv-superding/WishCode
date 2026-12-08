"""违规代码与数据结构。

每个违规代码都有稳定字符串标识，便于测试断言与对外解释。
severity:
  * ``fatal``  —— 必然拒绝
  * ``deny``   —— 由策略层决定是否拒绝（默认拒绝）
  * ``warn``   —— 仅记录
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, List

FATAL = "fatal"
DENY = "deny"
WARN = "warn"

# --- 路径类 ---------------------------------------------------------------
EMPTY_PATH = "EMPTY_PATH"
PATH_TOO_LONG = "PATH_TOO_LONG"
TOO_MANY_SEGMENTS = "TOO_MANY_SEGMENTS"
BACKSLASH = "BACKSLASH"
ABSOLUTE_PATH = "ABSOLUTE_PATH"
DRIVE_LETTER = "DRIVE_LETTER"
UNC_PATH = "UNC_PATH"
CONTROL_CHAR = "CONTROL_CHAR"
INVISIBLE_CHAR = "INVISIBLE_CHAR"
PARENT_TRAVERSAL = "PARENT_TRAVERSAL"
CURRENT_DIR = "CURRENT_DIR"
EMPTY_SEGMENT = "EMPTY_SEGMENT"
WINDOWS_TRAILING = "WINDOWS_TRAILING"
WINDOWS_RESERVED = "WINDOWS_RESERVED"
HIDDEN_PATH = "HIDDEN_PATH"
GIT_DIR = "GIT_DIR"
UNICODE_CONFUSABLE = "UNICODE_CONFUSABLE"
SCRIPT_MIXING = "SCRIPT_MIXING"
CASE_CONFLICT = "CASE_CONFLICT"
SYMLINK = "SYMLINK"
SUBMODULE = "SUBMODULE"
FILE_MODE_ANOMALY = "FILE_MODE_ANOMALY"

# --- 身份类 ---------------------------------------------------------------
AUTHOR_MISSING = "AUTHOR_MISSING"
AUTHOR_ID_INVALID = "AUTHOR_ID_INVALID"
AUTHOR_UNKNOWN = "AUTHOR_UNKNOWN"
LOGIN_INVALID = "LOGIN_INVALID"
LOGIN_DRIFT = "LOGIN_DRIFT"

# --- 策略类 ---------------------------------------------------------------
REPO_BINDING_MISMATCH = "REPO_BINDING_MISMATCH"
PROTECTED_PATH = "PROTECTED_PATH"
OUTSIDE_ALLOWLIST = "OUTSIDE_ALLOWLIST"
NOT_PROJECT_OWNER = "NOT_PROJECT_OWNER"
PROJECT_UNREGISTERED = "PROJECT_UNREGISTERED"
PROJECT_SLUG_INVALID = "PROJECT_SLUG_INVALID"
PROJECT_SLUG_CONFLICT = "PROJECT_SLUG_CONFLICT"
SELF_ESCALATION = "SELF_ESCALATION"
IDENTITY_FILE_TAMPER = "IDENTITY_FILE_TAMPER"
REGISTRY_TAMPER = "REGISTRY_TAMPER"
BASE_BRANCH_NOT_ALLOWED = "BASE_BRANCH_NOT_ALLOWED"
TOO_MANY_FILES = "TOO_MANY_FILES"
DELETION_NOT_ALLOWED = "DELETION_NOT_ALLOWED"
RENAME_SOURCE_INVALID = "RENAME_SOURCE_INVALID"
INPUT_MALFORMED = "INPUT_MALFORMED"
SCHEMA_INVALID = "SCHEMA_INVALID"


@dataclass(frozen=True)
class Violation:
    code: str
    severity: str
    detail: str
    path: str | None = None

    def as_dict(self) -> Dict[str, Any]:
        out: Dict[str, Any] = {
            "code": self.code,
            "severity": self.severity,
            "detail": self.detail,
        }
        if self.path is not None:
            out["path"] = self.path
        return out


@dataclass
class Report:
    """验证结果。decision 只有 ACCEPT / REJECT 两种。"""

    decision: str = "REJECT"
    violations: List[Violation] = field(default_factory=list)
    checked_paths: List[str] = field(default_factory=list)
    author_id: int | None = None
    author_login: str | None = None
    role: str | None = None
    repo_id: int | None = None
    base_sha: str | None = None
    head_sha: str | None = None

    def add(self, v: Violation) -> None:
        self.violations.append(v)

    @property
    def blocking(self) -> List[Violation]:
        return [v for v in self.violations if v.severity in (FATAL, DENY)]

    def finalize(self) -> "Report":
        self.decision = "REJECT" if self.blocking else "ACCEPT"
        return self

    def as_dict(self) -> Dict[str, Any]:
        return {
            "decision": self.decision,
            "author": {"id": self.author_id, "login": self.author_login, "role": self.role},
            "repository": {"immutable_id": self.repo_id},
            "base_sha": self.base_sha,
            "head_sha": self.head_sha,
            "checked_paths": self.checked_paths,
            "violations": [v.as_dict() for v in self.violations],
            "summary": {
                "fatal": sum(1 for v in self.violations if v.severity == FATAL),
                "deny": sum(1 for v in self.violations if v.severity == DENY),
                "warn": sum(1 for v in self.violations if v.severity == WARN),
            },
        }
