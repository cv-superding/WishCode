"""GitHub中文表单规范化；正文仅作数据，身份来自网关API。"""
from __future__ import annotations

import re
from urllib.parse import urlsplit
from .control import Denied, positive
from .requests import validate

NEW_FIELDS = {'软件叫什么', '你想让它帮你做什么', '你用什么设备', '怎样算做好了', '技术偏好', '需要安装包吗', '是否接受共建申请', '补充说明'}
UPDATE_FIELDS = {'原来的需求单或项目链接', '你想改什么', '怎样算改好了', '补充说明'}
DEVICES = {'让WishBot帮我判断', 'Windows 电脑', 'macOS 电脑', 'Linux 电脑', '手机或平板', '浏览器（不限设备）'}
TECH = {'让WishBot选择', '网页（HTML/CSS/JavaScript）', 'Python', 'Go'}
PACKAGES = {'让WishBot解释并建议', '不需要，能直接用就好', '希望有 Windows 安装包或 exe'}
COLLAB = {'暂不接受（默认）', '接受申请，但每个人仍需我明确授权'}


def fields(body):
    if not isinstance(body, str) or len(body.encode()) > 32768:
        raise Denied('请求正文缺失或过大')
    if body.lstrip().startswith('{'):
        return None
    if '### 请求 JSON' in body:
        if '### 软件叫什么' in body or '### 原来的需求单或项目链接' in body:
            raise Denied('不能混合中文表单与JSON表单')
        return None
    result, current = {}, None
    for line in body.splitlines():
        if line.startswith('### '):
            current = line[4:].strip()
            if current in result:
                raise Denied('表单存在重复字段，不要在描述中伪造表单标题')
            result[current] = []
        elif current is not None:
            result[current].append(line)
        elif line.strip():
            return None
    keys = set(result)
    if '软件叫什么' in keys:
        allowed, required = NEW_FIELDS, {'软件叫什么', '你想让它帮你做什么'}
    elif '原来的需求单或项目链接' in keys:
        allowed, required = UPDATE_FIELDS, {'原来的需求单或项目链接', '你想改什么'}
    else:
        return None
    if not required <= keys or not keys <= allowed:
        raise Denied('表单字段缺失或出现未知字段，请用当前中文表单')
    normalized = {}
    for key, lines in result.items():
        value = '\n'.join(lines).strip()
        normalized[key] = '' if value == '_No response_' else value
    if any(not normalized[k] for k in required):
        raise Denied('请填写必填的名称、描述或原项目链接')
    return normalized


def choice(data, key, options, default):
    value = data.get(key) or default
    if value not in options:
        raise Denied(f'{key}选项非法')
    return value


def link_target(link, repo_name):
    """仅解析当前仓库Issue或项目tree链接，不下载用户给出的任意URL。"""
    if not isinstance(link, str) or any(c.isspace() or ord(c) < 32 for c in link):
        raise Denied('链接应为一个完整URL，不能夹杂空白或控制字符')
    try:
        url = urlsplit(link)
    except ValueError as exc:
        raise Denied('原项目链接格式非法') from exc
    if url.scheme != 'https' or url.netloc != 'github.com' or url.query or url.fragment:
        raise Denied('请填写当前仓库的完整原需求单或项目链接')
    prefix = '/' + repo_name + '/'
    if not url.path.startswith(prefix):
        raise Denied('只能关联当前仓库项目，不能用其他仓库冒领')
    path = url.path[len(prefix):].rstrip('/')
    issue = re.fullmatch(r'issues/([1-9][0-9]{0,11})', path)
    if issue:
        return ('issue', int(issue[1]))
    project = re.fullmatch(r'tree/(?:main|[0-9a-f]{40})/(projects/[A-Za-z0-9-]{1,39}/[a-z0-9-]{2,40})', path)
    if project:
        return ('directory', project[1])
    raise Denied('项目链接需指向原Issue或已登记的项目目录')


def normalize(data, actor, issue_number, target=None):
    if not positive(actor) or not positive(issue_number):
        raise Denied('缺少真实API身份/Issue编号')
    if '软件叫什么' in data:
        if len(data['软件叫什么']) > 100:
            raise Denied('软件名称请控制在100字以内')
        device = choice(data, '你用什么设备', DEVICES, '让WishBot帮我判断')
        tech = choice(data, '技术偏好', TECH, '让WishBot选择')
        package = choice(data, '需要安装包吗', PACKAGES, '让WishBot解释并建议')
        collaboration = choice(data, '是否接受共建申请', COLLAB, '暂不接受（默认）')
        # 唯一slug来自真实Issue编号，不要求新手填写或从提示文字猜身份。
        request = dict(schema_version=1, type='new', owner_id=actor, project=f'wish-{issue_number}',
                       issue=issue_number, template={'Python': 'python', 'Go': 'go'}.get(tech, 'web'),
                       collaboration_enabled=False, features=[data['你想让它帮你做什么']],
                       change=f"新建：{data['软件叫什么']}\n设备：{device}\n技术偏好：{tech}\n安装包意愿：{package}\n共建申请意愿：{collaboration}\n需求：{data['你想让它帮你做什么']}\n补充：{data.get('补充说明', '')}",
                       acceptance=[data.get('怎样算做好了') or '待受理时与请求者确认具体验收条件，不自动宣称已验收'])
    else:
        if target is None:
            raise Denied('原项目尚未可信登记，请等待运营者受理，不能猜测归属')
        request = dict(schema_version=1, type='update', owner_id=target['owner'], project=target['slug'],
                       issue=target['origin_issue'], change=data['你想改什么'] + '\n补充：' + data.get('补充说明', ''),
                       acceptance=[data.get('怎样算改好了') or '待受理时确认更新验收条件，其他功能保留'])
    return validate(request)
