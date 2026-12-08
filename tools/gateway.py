"""本机唯一受信控制入口；固定数据库路径，不接受公众选择调度域。

仅运营编排调用。CLI 本身不是 OS 权限边界，持相同账号的任意 agent 仍能绕过；
未接上受限制的 worker 启动/副作用代理前不能宣称实际3项目硬上限。
"""
from __future__ import annotations

import argparse
import json
import re
import sqlite3
import stat
import subprocess
import sys
import time
from pathlib import Path

from .control import Control, Denied, REPO_ID, positive, project_key
from .project_io import GitHub
from .requests import extract, validate, strict_json


def no_links(path):
    """受信目录仍必须独占；本检查不是对同账号恶意进程的 TOCTOU 隔离。"""
    path = Path(path).absolute()
    for item in [path, *path.parents]:
        info = item.lstat()
        if stat.S_ISLNK(info.st_mode) or getattr(info, 'st_file_attributes', 0) & 0x400:
            raise Denied('控制输入/工作根不允许链接或 reparse point')
    return path


def owner_manifest_request(control, api, manifest):
    """显式监督导入：API原作者的历史Markdown规范化，不供公众自动化调用。"""
    repo = api.verify()
    if repo.get('id') != REPO_ID or repo.get('owner', {}).get('id') != 105969686:
        raise Denied('仓库 immutable ID 不匹配')
    if not isinstance(manifest, dict) or set(manifest) != {'schema_version', 'repository_id', 'source', 'request'}:
        raise Denied('受信 manifest 字段非法')
    if type(manifest['schema_version']) is not int or manifest['schema_version'] != 1 or manifest['repository_id'] != REPO_ID:
        raise Denied('manifest 版本/仓库不匹配')
    source = manifest['source']
    fields = {'number', 'id', 'url', 'html_url', 'title', 'body', 'updated_at', 'author_id'}
    if not isinstance(source, dict) or set(source) != fields or not positive(source['number']):
        raise Denied('manifest 原始 Issue 证据不完整')
    issue = api.get(f"issues/{source['number']}")
    author = issue.get('user', {})
    if issue.get('state') != 'open' or 'pull_request' in issue or author.get('type') != 'User' or author.get('id') != 105969686:
        raise Denied('Markdown监督导入仅限已核实原作者为仓库所有者的打开 Issue')
    actual = {key: issue.get(key) for key in fields - {'author_id'}}
    actual['author_id'] = author['id']
    if actual != source or issue.get('url') != f'https://api.github.com/repos/{api.name}/issues/{source["number"]}':
        raise Denied('Issue已变化或原始绑定不匹配；必须重新人工审核，禁止静默重新规范化')
    if not isinstance(source['body'], str) or len(source['body'].encode()) > 32768:
        raise Denied('原始Issue正文缺失或过大')
    data = validate(manifest['request'])
    if data['type'] != 'new' or data['owner_id'] != author['id'] or data['issue'] != source['number'] or data['collaboration_enabled'] is not False:
        raise Denied('监督导入仅登记原作者新项目，默认不授权任何协作者')
    event_id = f'{REPO_ID}:issue:{source["number"]}'
    # 原始全文和规范化结果在同一事件摘要中，重试/编辑不可偷换。
    evidence = dict(data, normalized_source=source)
    project = control.register(author['id'], author['login'], data['project'], False, event_id, evidence)
    return {'status': 'authorized-request', 'project': project['key'], 'actor': author['id'],
            'scope': 'update', 'request_id': event_id, 'normalization': 'supervised-owner-manifest'}


def load_manifest(name):
    if not isinstance(name, str) or not re.fullmatch(r'[a-z0-9][a-z0-9-]{0,70}\.json', name):
        raise Denied('manifest 只能指定控制根内文件名，不能传任意路径')
    path = no_links(CONTROL_ROOT / 'manifests' / name)
    info = path.stat()
    if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1 or info.st_size > 65536:
        raise Denied('manifest 必须为独占普通小文件')
    return strict_json(path.read_text(encoding='utf-8'))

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
    from .forms import fields, normalize, link_target
    form = fields(event.get('body'))
    if form is None:
        data = validate(extract(event.get('body')))
    else:
        target = None
        if '原来的需求单或项目链接' in form:
            kind, value = link_target(form['原来的需求单或项目链接'], api.name)
            column = 'origin_issue' if kind == 'issue' else 'directory'
            rows = control.db.execute(f'SELECT * FROM projects WHERE {column}=?', (value,)).fetchall()
            if len(rows) != 1 or rows[0]['origin_issue'] is None:
                raise Denied('原项目尚未受理或关联不唯一，请在原需求单等待确认')
            target = dict(rows[0])
            original = api.get(f'issues/{target["origin_issue"]}')
            if original.get('number') != target['origin_issue'] or 'pull_request' in original or original.get('user', {}).get('id') != target['owner'] or original.get('user', {}).get('type') != 'User':
                raise Denied('原Issue作者与受信项目归属不一致')
        data = normalize(form, author['id'], issue_number, target)
    if data['type'] == 'new' and data['issue'] not in {0, issue_number}:
        raise Denied('new 的关联 Issue 必须为0或当前 API Issue')
    key = project_key(data["owner_id"], data["project"])
    event_id = f"{REPO_ID}:{'issue' if comment_id is None else 'comment'}:{issue_number if comment_id is None else comment_id}"
    if data["type"] == "new":
        if comment_id is not None or data["owner_id"] != author["id"]:
            raise Denied("new 必须为本人新建的 Issue，不能冒领他人项目")
        data['issue'] = issue_number
        evidence = dict(data, form_body=event['body']) if form is not None else data
        project = control.register(author["id"], author["login"], data["project"], data["collaboration_enabled"], event_id, evidence)
        return {"status": "authorized-request", "project": project["key"], "actor": author["id"],
                "scope": "update", "request_id": event_id, "manifest": data}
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
        control._event(event_id, dict(data, form_body=event['body']) if form is not None else data)
    return {"status": "authorized-request", "project": key, "actor": author["id"],
            "scope": data["type"], "request_id": event_id, "manifest": data}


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
    parser.add_argument('--supervised', action='store_true',
                        help='仅可信运营者显式使用；不是OS权限隔离，不允许无人值守自动化自行添加')
    pr_command = commands.add_parser('ingest-pr')
    pr_command.add_argument('--pr', type=int, required=True)
    request = commands.add_parser("ingest")
    request.add_argument("--issue", type=int, required=True)
    request.add_argument("--comment", type=int)
    request.add_argument('--manifest')
    queue = commands.add_parser("enqueue")
    queue.add_argument("--issue", required=True, type=int)
    queue.add_argument("--comment", type=int)
    queue.add_argument("--sha", required=True)
    queue.add_argument('--manifest')
    claim = commands.add_parser("claim")
    claim.add_argument("--worker", required=True)
    claim.add_argument('--ttl', type=int, default=120)
    heartbeat = commands.add_parser('heartbeat')
    heartbeat.add_argument('--job', required=True)
    heartbeat.add_argument('--worker', required=True)
    heartbeat.add_argument('--fence', required=True, type=int)
    heartbeat.add_argument('--ttl', type=int, default=120)
    guard = commands.add_parser("guard")
    guard.add_argument("--job", required=True)
    guard.add_argument("--worker", required=True)
    guard.add_argument("--fence", required=True, type=int)
    bind = commands.add_parser('bind-chat')
    bind.add_argument('--job', required=True)
    bind.add_argument('--worker', required=True)
    bind.add_argument('--fence', required=True, type=int)
    bind.add_argument('--dispatch', required=True)
    bind.add_argument('--workspace', required=True, help='worker-show的真实worktreeId，非人类名称')
    commands.add_parser("status")
    commands.add_parser("export-registry")
    args = parser.parse_args(argv)
    try:
        if args.command in {'init', 'ingest', 'enqueue', 'ingest-pr', 'claim', 'heartbeat', 'bind-chat'} and not args.supervised:
            raise Denied('公众无人值守自动化尚未接通监督入口；失败关闭。仅可信运营可显式 --supervised')
        if args.command == "init":
            if not CONTROL_ROOT.parent.is_dir():
                raise Denied("安装根不存在")
            no_links(CONTROL_ROOT.parent)
            CONTROL_ROOT.mkdir(mode=0o700, exist_ok=True)
            no_links(CONTROL_ROOT)
            if DATABASE.exists():
                raise Denied('生产库已存在，不重复init；改用status并检查原状态')
            # 写在建库前：中断也留下证据；丢库/失败后不得盲目重试init。
            with (CONTROL_ROOT / 'initialization-attempt.json').open('x', encoding='utf-8') as marker:
                json.dump({'repository_id': REPO_ID, 'database': str(DATABASE),
                           'time': time.time(), 'state': 'initialization-attempt'}, marker)
        control = Control(DATABASE, create=args.command == 'init')
        try:
            if args.command in {"ingest", "enqueue"}:
                api = GitHub()
                if args.manifest:
                    if args.comment is not None:
                        raise Denied('监督manifest不能冒充API评论')
                    manifest = load_manifest(args.manifest)
                    if manifest.get('source', {}).get('number') != args.issue:
                        raise Denied('命令指定Issue与manifest不一致')
                    result = owner_manifest_request(control, api, manifest)
                else:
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
                result = control.claim(args.worker, args.ttl)
            elif args.command == 'heartbeat':
                control.heartbeat(args.job, args.fence, args.worker, args.ttl)
                with control.transaction():
                    result = control.guard(args.job, args.fence, args.worker)
            elif args.command == "guard":
                with control.transaction():
                    result = control.guard(args.job, args.fence, args.worker)
            elif args.command == 'bind-chat':
                from .orca_receipt import fetch_receipt
                with control.transaction():
                    job = control.guard(args.job, args.fence, args.worker)
                    project = control.project(job['project'])
                path = no_links(CONTROL_ROOT.parent / '.wishcode-clients' /
                                f'{project["owner"]}-{project["slug"]}-g{project["generation"]}')
                if not path.is_dir() or not args.workspace.endswith('::' + str(path)):
                    raise Denied('workspace必须是专属一级目录的真实Orca worktreeId')
                receipt = fetch_receipt(args.dispatch, args.workspace)
                control.bind_chat(project['key'], receipt, args.workspace, path,
                                  lease=dict(job_id=args.job, fence=args.fence, worker=args.worker))
                result = dict(control.db.execute('SELECT * FROM chats WHERE project=?', (project['key'],)).fetchone())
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
    except (Denied, OSError, sqlite3.Error, subprocess.TimeoutExpired) as exc:
        print(f"blocked: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
