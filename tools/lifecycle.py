"""受信交付与回收门禁。只接受可信 adapter 取得的远端证据，不执行公众代码。

当前尚无经验证的 handle-relative/reparse-safe 删除 adapter，因此所有平台拒删；
检查目录后直接 shutil.rmtree 不能解决 TOCTOU，禁止将它当作实现。
"""
from __future__ import annotations

import datetime as dt
import hashlib
import json
import os
import stat
from pathlib import Path

from .control import Denied, SHA

UTC = dt.timezone.utc


def iso(timestamp):
    return dt.datetime.fromtimestamp(timestamp, UTC).isoformat().replace("+00:00", "Z")


def timestamp(value):
    try:
        date = dt.datetime.fromisoformat(value.replace("Z", "+00:00"))
        if date.utcoffset() != dt.timedelta(0):
            raise ValueError("需要UTC")
        return date.timestamp()
    except (TypeError, ValueError, AttributeError) as exc:
        raise Denied("时间必须是 UTC ISO8601") from exc


def checked_path(work_root, candidate):
    root, path = Path(work_root).absolute(), Path(candidate).absolute()
    if path.parent != root or path == root or not root.is_dir():
        raise Denied("只允许独占客户根下一级专属目录，不能删父目录/基础设施")
    for item in [path, root, *root.parents]:
        st = item.lstat()
        if stat.S_ISLNK(st.st_mode) or getattr(st, "st_file_attributes", 0) & 0x400:
            raise Denied("路径含 symlink/reparse point，拒绝")
    return root, path


def inventory(path):
    """不跟随链接，返回内容指纹；未知文件/未上传改动均令比对失败。"""
    result = {}
    for current, dirs, names in os.walk(path, followlinks=False):
        for name in dirs+names:
            entry = Path(current) / name
            st = entry.lstat()
            if stat.S_ISLNK(st.st_mode) or getattr(st, "st_file_attributes", 0) & 0x400 or st.st_nlink > 1 and not stat.S_ISDIR(st.st_mode):
                raise Denied("回收目录含链接/reparse/hardlink")
            if not stat.S_ISDIR(st.st_mode) and not stat.S_ISREG(st.st_mode):
                raise Denied("回收目录含特殊文件")
            if stat.S_ISREG(st.st_mode):
                if st.st_size > 32*1024*1024:
                    raise Denied("回收文件超过检查上限")
                result[entry.relative_to(path).as_posix()] = hashlib.sha256(entry.read_bytes()).hexdigest()
    return result


def record_delivery(control, key, work_root, evidence):
    """由可信发布 adapter 在验收和下载校验后调用；不是公众接受 API。"""
    with control.transaction():
        project = control.project(key)
        chat = control.db.execute("SELECT * FROM chats WHERE project=?", (key,)).fetchone()
        if not chat or chat["generation"] != project["generation"]:
            raise Denied("缺少本 generation 的独立聊天记录")
        _, path = checked_path(work_root, chat["path"])
        if control.db.execute("SELECT 1 FROM jobs WHERE project=? AND state IN ('active','quarantined')", (key,)).fetchone():
            raise Denied("先确认 worker 终止，再完成交付登记")
        if evidence.get("sha") is None or not SHA.fullmatch(evidence["sha"]) or evidence.get("remote_commit") != evidence["sha"]:
            raise Denied("远端源码 SHA 尚未核实")
        if evidence.get("accepted") is not True or evidence.get("source_review_sha") != evidence["sha"]:
            raise Denied("未完成最终 SHA 验收/秘密审核")
        assets = evidence.get("assets")
        if not isinstance(assets, list) or not assets:
            raise Denied("没有可下载 ZIP")
        for asset in assets:
            if type(asset.get("id")) is not int or asset["id"] <= 0 or asset.get("downloaded_sha256") != asset.get("sha256") or not isinstance(asset.get("sha256"), str) or len(asset["sha256"]) != 64:
                raise Denied("资产下载/校验和证据不完整")
        if evidence.get("uploaded_inventory") != inventory(path):
            raise Denied("存在未上传改动或未证明可删除的文件")
        now = control.clock()
        data = {"owner_id": project["owner"], "project": key, "generation": project["generation"],
                "sha": evidence["sha"], "completed_at": iso(now), "cleanup_at": iso(now+86400),
                "workspace": chat["workspace"], "path": str(path), "assets": assets,
                "inventory": evidence["uploaded_inventory"], "wait_id": None, "status": "retained"}
        old = control.db.execute("SELECT * FROM deliveries WHERE project=?", (key,)).fetchone()
        if old and old["generation"] == project["generation"]:
            prior = json.loads(old["data"])
            if prior["sha"] != data["sha"] or prior["inventory"] != data["inventory"]:
                raise Denied("交付幂等键冲突")
            return prior
        control.db.execute("INSERT OR REPLACE INTO deliveries VALUES(?,?,?)", (key, project["generation"], json.dumps(data)))
        return data


def bind_wait(control, key, generation, wait_id):
    with control.transaction():
        row = control.db.execute("SELECT * FROM deliveries WHERE project=?", (key,)).fetchone()
        if not row or row["generation"] != generation or control.project(key)["generation"] != generation:
            raise Denied("旧 generation 不能登记回收 wait")
        data = json.loads(row["data"])
        if data["wait_id"] and data["wait_id"] != wait_id:
            raise Denied("已存在回收 wait，禁止重复创建")
        data["wait_id"] = wait_id
        control.db.execute("UPDATE deliveries SET data=? WHERE project=?", (json.dumps(data), key))


def cleanup(control, key, generation, work_root, remote_verifier, worker_verifier):
    """持全局数据库写锁覆盖核验与删除；可信外部 adapter 每次重新取证。

    remote_verifier(data) 必须重新确认 commit 与每个 asset ID、实际下载 hash。
    worker_verifier(data) 必须核实绑定聊天与所有构建子进程已经确证退出。
    回调不接收公众输入；未知/网络失败/timeout 必须返回 False 或抛错。
    """
    with control.transaction():
        p = control.project(key)
        row = control.db.execute("SELECT * FROM deliveries WHERE project=?", (key,)).fetchone()
        if not row or p["generation"] != generation or row["generation"] != generation:
            raise Denied("旧回收任务失效；不能删除新迭代")
        data = json.loads(row["data"])
        if data["status"] == "cleaned":
            return False
        if control.clock() < timestamp(data["cleanup_at"]):
            raise Denied("尚未满24h")
        if control.db.execute("SELECT 1 FROM jobs WHERE project=? AND state IN ('active','quarantined','queued')", (key,)).fetchone():
            raise Denied("存在新请求或未结束 worker，禁止删除")
        chat = control.db.execute("SELECT * FROM chats WHERE project=?", (key,)).fetchone()
        if not chat or chat["path"] != data["path"] or chat["workspace"] != data["workspace"]:
            raise Denied("工作区归属不匹配")
        root, path = checked_path(work_root, data["path"])
        if worker_verifier(data) is not True:
            raise Denied("没有 worker/构建进程确证终止证据")
        if remote_verifier(data) is not True:
            raise Denied("远端 commit/ZIP/校验和缺失或不可核实")
        if inventory(path) != data["inventory"]:
            raise Denied("含未上传/新增/被修改文件，拒绝删除")
        # 不调用先检查再 rmtree 的不安全实现。尚无生产验证的 OS 删除 adapter，
        # Windows/POSIX 均保持 blocked；前置检查通过也不等于已经删除。
        raise Denied("当前平台缺少已验证 handle-relative 安全删除 adapter；不执行删除")
