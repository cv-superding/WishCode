"""可信运营的真实 Orca dispatch -> chat 回执校验；不是进程退出证明。"""
from __future__ import annotations

import json
import re
import subprocess
from pathlib import Path

from .control import Denied

ORCA = Path('C:/Users/29436/AppData/Local/Programs/orca/resources/bin/orca.exe')


def normalize_dispatch(data, dispatch, workspace):
    """只支持已核实的新 structured 启动；复用回执缺字段时拒绝猜测。"""
    try:
        if data['ok'] is not True:
            raise Denied('Orca未返回成功证据')
        result = data['result']
        d, worker = result['dispatch'], result['worker']
        options = worker['startOptions']
        if d['id'] != dispatch or worker['dispatchId'] != dispatch or d['status'] != 'dispatched':
            raise Denied('dispatch不匹配或已结束')
        if worker['worktreeId'] != workspace or options['resolvedWorktreeId'] != workspace:
            raise Denied('客户workspace不匹配')
        if options['mode']['mode'] != 'structured':
            raise Denied('不是新structured chat启动，禁止terminal或未知fallback')
        observation = result['observation']
        if observation.get('exactWorker') is not True or observation.get('status') != 'live':
            raise Denied('无法核实exact worker存活状态')
        launch = options['launch']['effective']
        if launch['agent'] != 'claude' or launch['model'] != 'group/xingchi-gpt6[1m]' or launch['effort'] not in {'high', 'xhigh', 'max'}:
            raise Denied('实际模型/agent/effort不匹配')
        session = d['processIncarnation'].removeprefix('structured:')
        if not session or d['processIncarnation'] != 'structured:' + session:
            raise Denied('缺少真实structured session标识')
        sessions = {e.get('sessionId') for e in worker['effects']
                    if e.get('role') == 'agent' and e.get('sessionId')}
        if sessions != {session}:
            raise Denied('effects session与processIncarnation不一致')
        return dict(surface='chat', agent='claude', sessionId=session,
                    launch=dict(model=launch['model'], effort=launch['effort']))
    except (KeyError, TypeError, AttributeError) as exc:
        raise Denied('Orca回执字段缺失/形状不支持，拒绝猜测') from exc


def fetch_receipt(dispatch, workspace):
    if not isinstance(dispatch, str) or not re.fullmatch(r'ctx_[0-9a-f]{12}', dispatch):
        raise Denied('dispatch ID 非法')
    process = subprocess.run([str(ORCA), 'orchestration', 'worker-show', '--environment', 'local',
                              '--dispatch', dispatch, '--full', '--json'],
                             cwd=Path(__file__).resolve().parents[1], capture_output=True, timeout=60)
    if process.returncode or len(process.stdout) > 2 * 1024 * 1024:
        raise Denied('Orca查询失败或过大；保留租约，禁止重复启动')
    try:
        data = json.loads(process.stdout)
    except (ValueError, UnicodeError) as exc:
        raise Denied('Orca回执不是JSON') from exc
    return normalize_dispatch(data, dispatch, workspace)
