"""本机唯一受信控制入口；固定数据库路径，不接受公众选择调度域。

仅运营编排调用。CLI 本身不是 OS 权限边界，持相同账号的任意 agent 仍能绕过；
未接上受限制的 worker 启动/副作用代理前不能宣称实际3项目硬上限。
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .control import Control, Denied, REPO_ID, positive, project_key
from .project_io import GitHub
from .requests import extract, validate

CONTROL_ROOT = Path("F:/Code/Orca-Projects/Bots-WorkSpace/WishCode/.wishcode-control")
DATABASE = CONTROL_ROOT / "state.sqlite3"


def api_request(control, api, issue_number, comment_id=None):
    """只从直接 API 响应取 user.id，不相信正文签名/复制授权块。"""
    api.verify()
    if not positive(issue_number) or comment_id is not None and not positive(comment_id):
        raise Denied("Issue/comment ID 非法")
    issue = api.get(f"issues/{issue_number}")
    if issue.get("number") != issue_number or "pull_request" in issue or issue.get("state") != "open":
        raise Denied("必须是当前仓库已打开的普通 Issue")
    event = issue if comment_id is None else api.get(f"issues/comments/{comment_id}")
    if comment_id is not None and (event.get("id") != comment_id or event.get("issue_url") != issue.get("url")):
        raise Denied("评论不属于目标 Issue")
    author = event.get("user", {})
    if not positive(author.get("id")) or author.get("type") != "User":
        raise Denied("真实 API user ID 缺失或非用户")
    data = validate(extract(event.get("body")))
    if data['type'] == 'new' and data['issue'] not in {0, issue_number}:
        raise Denied('new 的关联 Issue 必须为0或当前 API Issue')
    key = project_key(data["owner_id"], data["project"])
    event_id = f"{REPO_ID}:{'issue' if comment_id is None else 'comment'}:{issue_number if comment_id is None else comment_id}"
    if data["type"] == "new":
        if comment_id is not None or data["owner_id"] != author["id"]:
            raise Denied("new 必须为本人新建的 Issue，不能冒领他人项目")
        data['issue'] = issue_number
        project = control.register(author["id"], author["login"], data["project"], data["collaboration_enabled"], event_id, data)
        return {"status": "authorized-request", "project": project["key"], "actor": author["id"],
                "scope": "update", "request_id": event_id}
    project = control.project(key)
    if project['origin_issue'] is not None and data['issue'] != project['origin_issue']:
        raise Denied('关联 Issue 不匹配受信项目原始登记')
    if data["type"] == "collaboration":
        if data["action"] == "request":
            if data["collaborator_id"] != author["id"]:
                raise Denied("申请者只能提议授权本人")
            return {"status": "proposal-only", "project": key, "actor": author["id"]}
        if comment_id is None:
            raise Denied("授权/撤销必须为原作者新发表的 API 评论，不采纳 Issue 编辑")
        control.authorize(key, author["id"], data["collaborator_id"], data["scopes"], data["action"], event_id)
        return {"status": "authorization-recorded", "project": key}
    # 请求只验证是否有实施权限；尚未取得槽，不能在这里启动 worker。
    if not control.allowed(key, author["id"], data["type"]):
        return {"status": "proposal-only", "project": key, "actor": author["id"]}
    with control.transaction():
        control._event(event_id, data)
    return {"status": "authorized-request", "project": key, "actor": author["id"],
            "scope": data["type"], "request_id": event_id}


def api_pull_request(control, api, number):
    api.verify()
    if not positive(number):
        raise Denied('PR 编号非法')
    pr = api.get(f'pulls/{number}')
    if pr.get('number') != number or pr.get('state') != 'open' or pr.get('base', {}).get('ref') != 'main':
        raise Denied('只受理当前仓库指向 main 的打开 PR')
    if pr.get('base', {}).get('repo', {}).get('id') != REPO_ID:
        raise Denied('PR base 仓库不匹配')
    actor = pr.get('user', {})
    if actor.get('type') != 'User' or not positive(actor.get('id')):
        raise Denied('PR API 作者不可核实')
    data = validate(extract(pr.get('body')))
    if data['type'] != 'code-contribution':
        raise Denied('项目 PR 必须声明 code-contribution')
    key = project_key(data['owner_id'], data['project'])
    project = control.project(key)
    if project['origin_issue'] is None or data['issue'] != project['origin_issue']:
        raise Denied('PR 缺少可信原项目 Issue 关联')
    from .control import SHA
    sha = pr.get('head', {}).get('sha', '')
    if not SHA.fullmatch(sha):
        raise Denied('PR head SHA 非法')
    # 未授权 PR 仍是提议，不允许实施；git mode/完整 diff 由可信 CI 与最终 SHA 复核。
    if control.allowed(key, actor['id'], 'code-contribution'):
        with control.transaction():
            control._event(f'{REPO_ID}:pr:{number}:{sha}', data)
    return {'status': 'authorized-request' if control.allowed(key, actor['id'], 'code-contribution') else 'proposal-only',
            'project': key, 'actor': actor['id'], 'scope': 'code-contribution', 'sha': sha,
            'request_id': f'{REPO_ID}:pr:{number}:{sha}'}


def main(argv=None):
    parser = argparse.ArgumentParser(description="WishCode 本机共享控制入口（仅可信运营）")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("init")
    pr_command = commands.add_parser('ingest-pr')
    pr_command.add_argument('--pr', type=int, required=True)
    request = commands.add_parser("ingest")
    request.add_argument("--issue", type=int, required=True)
    request.add_argument("--comment", type=int)
    queue = commands.add_parser("enqueue")
    queue.add_argument("--issue", required=True, type=int)
    queue.add_argument("--comment", type=int)
    queue.add_argument("--sha", required=True)
    claim = commands.add_parser("claim")
    claim.add_argument("--worker", required=True)
    guard = commands.add_parser("guard")
    guard.add_argument("--job", required=True)
    guard.add_argument("--worker", required=True)
    guard.add_argument("--fence", required=True, type=int)
    commands.add_parser("status")
    commands.add_parser("export-registry")
    args = parser.parse_args(argv)
    try:
        if args.command == "init":
            if not CONTROL_ROOT.parent.is_dir():
                raise Denied("安装根不存在")
            CONTROL_ROOT.mkdir(mode=0o700, exist_ok=True)
        control = Control(DATABASE, create=args.command == 'init')
        try:
            if args.command in {"ingest", "enqueue"}:
                api = GitHub()
                result = api_request(control, api, args.issue, args.comment)
                if args.command == "enqueue":
                    if result["status"] != "authorized-request":
                        raise Denied("仅已核实身份的 update/code-contribution 可入队；new 先登记再走可信受理")
                    from .control import SHA
                    if not SHA.fullmatch(args.sha) or api.get(f'git/commits/{args.sha}').get('sha') != args.sha:
                        raise Denied('远端 commit SHA 不匹配')
                    result = control.enqueue(result["request_id"], result["project"], result["actor"], result["scope"], args.sha)
            elif args.command == 'ingest-pr':
                result = api_pull_request(control, GitHub(), args.pr)
            elif args.command == "claim":
                result = control.claim(args.worker)
            elif args.command == "guard":
                with control.transaction():
                    result = control.guard(args.job, args.fence, args.worker)
            elif args.command == "export-registry":
                result = control.export_registry()
            elif args.command == "status":
                result = [dict(row) for row in control.db.execute("SELECT * FROM jobs ORDER BY created,id")]
            else:
                result = {"database": str(DATABASE), "repository_id": REPO_ID, "actual_worker_limit_verified": False}
            print(json.dumps(result, ensure_ascii=False, indent=2))
        finally:
            control.close()
        return 0
    except (Denied, OSError) as exc:
        print(f"blocked: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
