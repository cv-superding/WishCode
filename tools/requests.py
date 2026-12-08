"""Issue/PR 中的结构化 JSON 仅作数据；真实身份只能由 GitHub API 提供。"""
from __future__ import annotations

import json
from .control import Denied, positive, project_key

SCOPES = {"update", "code-contribution"}


def strict_json(text):
    def pairs(items):
        result = {}
        for key, value in items:
            if key in result:
                raise Denied("JSON 不允许重复键")
            result[key] = value
        return result
    try:
        return json.loads(text, object_pairs_hook=pairs,
                          parse_constant=lambda value: (_ for _ in ()).throw(Denied("禁止非有限 JSON 数值")))
    except (ValueError, TypeError) as exc:
        raise Denied("请求不是合法 JSON") from exc


def extract(body):
    """支持完整 JSON 评论或 GitHub 表单的唯一“请求 JSON”字段，不猜标题/标签。"""
    if not isinstance(body, str) or len(body.encode()) > 32768:
        raise Denied("请求正文缺失或过大")
    text = body.strip()
    if text.startswith("{"):
        return strict_json(text)
    sections = {}
    current = None
    for line in body.splitlines():
        if line.startswith("### "):
            current = line[4:].strip()
            if current in sections:
                raise Denied("表单存在重复字段")
            sections[current] = []
        elif current:
            sections[current].append(line)
    if "请求 JSON" not in sections:
        raise Denied("缺少请求 JSON 字段；标题和标签不能授权")
    raw = "\n".join(sections["请求 JSON"]).strip()
    data = strict_json(raw)
    if not isinstance(data, dict):
        raise Denied('请求 JSON 必须是对象')
    if data.get("type") == "new":
        option = "\n".join(sections.get("是否允许多人共建", [])).strip()
        if option not in {"否（默认）", "是（仍需逐人授权）"}:
            raise Denied("必须明确选择多人共建选项")
        data["collaboration_enabled"] = option == "是（仍需逐人授权）"
    return data


def validate(data):
    if not isinstance(data, dict) or type(data.get('schema_version')) is not int or data.get("schema_version") != 1:
        raise Denied("请求 schema_version 必须为1")
    kind = data.get("type")
    common = {"schema_version", "type", "owner_id", "project", "issue", "change", "acceptance"}
    extra = {"new": {"template", "features", "collaboration_enabled"}, "update": set(),
             "code-contribution": set(), "collaboration": {"action", "collaborator_id", "scopes"}}
    if not isinstance(kind, str) or kind not in extra or set(data) != common | extra[kind]:
        raise Denied("未知请求类型、缺字段或多余字段")
    project_key(data["owner_id"], data["project"])
    if not positive(data["issue"]) and not (kind == "new" and type(data["issue"]) is int and data["issue"] == 0):
        raise Denied("关联 Issue 必须为正整数；new 用0代表本条 Issue")
    if not isinstance(data["change"], str) or not 1 <= len(data["change"]) <= 4000:
        raise Denied("必须写清修改类型/目标")
    if not isinstance(data["acceptance"], list) or not data["acceptance"] or any(
            not isinstance(v, str) or not 1 <= len(v) <= 2000 for v in data["acceptance"]):
        raise Denied("验收条件必须为非空字符串数组")
    if kind == "new":
        if not isinstance(data['template'], str) or data["template"] not in {"python", "go", "web"} or type(data["collaboration_enabled"]) is not bool:
            raise Denied("模板/共建选项非法")
        if not isinstance(data["features"], list) or not data["features"] or any(not isinstance(v, str) or not v for v in data["features"]):
            raise Denied("新建必须列出功能")
    if kind == "collaboration":
        if not isinstance(data['action'], str) or data["action"] not in {"request", "grant", "revoke", "enable", "disable"}:
            raise Denied("协作动作非法")
        if not positive(data["collaborator_id"]) or not isinstance(data["scopes"], list) or not data["scopes"] or any(not isinstance(scope, str) for scope in data['scopes']) or not set(data["scopes"]) <= SCOPES:
            raise Denied("必须指定单人 numeric ID 和限定范围")
    return data
