"""每项目版本源码 ZIP 发布流程；无客户版本时不调用，无空 Release。

只从固定 commit 的 tree/blob 打包，不执行项目脚本。验收证明与授权须来自
受信控制面。平台可执行发布尚未接入已验证沙箱，因此此入口不接受 executable。
"""
from __future__ import annotations

import hashlib
import json
import subprocess
import tempfile
from pathlib import Path

from .control import Denied
from .project_io import fetch_project, source_zip, GitHub


def release_enabled():
    policy = json.loads((Path(__file__).resolve().parents[1] / 'policy/repo.json').read_text(encoding='utf-8'))
    return policy.get('release', {}).get('enabled') is True


def publish_source(control, job_id, fence, worker, version, acceptance, api, backend):
    if not release_enabled():
        raise Denied('受信发布策略默认关闭；未通过真实发布验收前不能调用上传')
    # 锁覆盖最终授权/证据检查及发布副作用，撤销和新一代不能在中间竞态穿插。
    with control.transaction():
        job=control.guard(job_id,fence,worker)
        project=control.project(job['project'])
        sha=job['sha']
        if acceptance != {'sha':sha,'accepted':True,'source_reviewed':True,'secrets_reviewed':True}:
            raise Denied('必须完成固定 SHA 的源码验收与秘密审核；单纯测试绿灯不足')
        files=fetch_project(api,sha,project['directory'])
        artifact=source_zip(files,project['owner'],project['slug'],version,sha)
        # 防止下载/打包耗时后用过期租约发布。
        control.guard(job_id,fence,worker)
        notes=(f"WishCode source-only\ncommit: {sha}\n"
               f"asset: {artifact['name']}\nSHA256: {artifact['sha256']}\n"
               "源码包；未运行公众代码，不包含/不宣称平台可执行程序。\n"
               "agent：claude；模型展示名：gpt6.1sol；配置路由：group/xingchi-gpt6[1m]；"
               "底层模型由路由决定、尚未独立确认。项目参与历史及实际验收见本版本README，"
               "不据此标注推定历史版本全程使用该模型。\n")
        release=backend.ensure_draft(artifact['tag'],sha,notes)
        control.guard(job_id,fence,worker)
        asset=backend.ensure_asset(release,artifact['name'],artifact['data'])
        if hashlib.sha256(backend.download(asset)).hexdigest()!=artifact['sha256']:
            raise Denied('远端 ZIP 下载 SHA256 不匹配；保留草稿，不宣称交付')
        checksums=f"{artifact['sha256']}  {artifact['name']}\n".encode()
        checksum_asset=backend.ensure_asset(release,'SHA256SUMS.txt',checksums)
        if backend.download(checksum_asset)!=checksums:
            raise Denied('远端校验和资产不匹配')
        control.guard(job_id,fence,worker)
        backend.finish(release)
        return {'tag':artifact['tag'],'sha':sha,'assets':[{'id':asset['id'],'name':artifact['name'],
                'sha256':artifact['sha256'],'downloaded_sha256':artifact['sha256']}],
                'kind':'source','runtime_verified':False}


class GitHubReleases:
    """已验收项目的可信 adapter；每项写入先读现有远端状态，重试不覆盖资产。"""
    def __init__(self, api: GitHub):
        self.api=api
    def command(self,args,binary=False):
        result=subprocess.run(['gh',*args],cwd=Path(__file__).resolve().parent.parent,
                              capture_output=True,timeout=120,check=False)
        if result.returncode:
            raise Denied('Release 操作失败；先读取远端恢复，不盲目重复写入')
        return result.stdout if binary else result.stdout.decode('utf-8')
    def ensure_draft(self,tag,sha,notes):
        # 分页读取包含 draft 的 release；tag 本身不能证明固定 commit。
        releases=json.loads(self.command(['api',f'repos/{self.api.name}/releases','--paginate','--slurp']))
        matching=[r for page in releases for r in page if r['tag_name']==tag]
        if len(matching)>1:raise Denied('Release tag 不唯一')
        # 每次重试都核对真实 tag，不把可滞后的 target_commitish 当作 tag 指向证明。
        tags=json.loads(self.command(['api',f'repos/{self.api.name}/tags','--paginate','--slurp']))
        if any(t['name']==tag and t['commit']['sha']!=sha for page in tags for t in page):
            raise Denied('既有 tag 指向不同 SHA')
        if matching:
            release=matching[0]
            if release['body']!=notes or release['target_commitish']!=sha:
                raise Denied('已有相同版本但 SHA/校验和不同，禁止覆盖')
            return release
        with tempfile.TemporaryDirectory(prefix='wishcode-release-notes-') as tmp:
            path=Path(tmp)/'notes.txt'
            path.write_text(notes,encoding='utf-8')
            self.command(['release','create',tag,'--repo',self.api.name,'--target',sha,
                          '--draft','--title',tag,'--notes-file',str(path)])
        return self.api.get(f'releases/tags/{tag}')
    def ensure_asset(self,release,name,data):
        current=self.api.get(f"releases/{release['id']}")
        existing=[a for a in current.get('assets',[]) if a['name']==name]
        if existing:
            if len(existing)!=1 or self.download(existing[0])!=data:
                raise Denied('已有资产内容不同，禁止 clobber')
            return existing[0]
        if not current['draft']:
            raise Denied('不能向已发布的不完整版本追加资产；需人工恢复')
        with tempfile.TemporaryDirectory(prefix='wishcode-source-') as tmp:
            path=Path(tmp)/name
            path.write_bytes(data)
            self.command(['release','upload',release['tag_name'],str(path),'--repo',self.api.name])
        current=self.api.get(f"releases/{release['id']}")
        matching=[a for a in current.get('assets',[]) if a['name']==name]
        if len(matching)!=1:raise Denied('上传后无法唯一确认资产')
        return matching[0]
    def download(self,asset):
        if type(asset.get('id')) is not int or asset['id']<=0 or asset.get('size',0)>32*1024*1024:
            raise Denied('资产 ID/大小非法')
        return self.command(['api',f"repos/{self.api.name}/releases/assets/{asset['id']}",
                             '-H','Accept: application/octet-stream'],binary=True)
    def finish(self,release):
        current=self.api.get(f"releases/{release['id']}")
        if current['draft']:
            self.command(['release','edit',release['tag_name'],'--repo',self.api.name,'--draft=false','--latest=false'])
        ref = self.api.get(f"git/ref/tags/{release['tag_name']}").get('object', {})
        for _ in range(8):
            if ref.get('type') != 'tag':
                break
            ref = self.api.get(f"git/tags/{ref['sha']}").get('object', {})
        if ref.get('type') != 'commit' or ref.get('sha') != release['target_commitish']:
            raise Denied('发布后真实 tag 未绑定交付 SHA；不能标记已交付，需人工恢复')
