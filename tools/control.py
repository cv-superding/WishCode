"""受信控制面：SQLite 原子排队、授权、租约与交付元数据；不得从公众 checkout 运行。

数据库必须位于基础设施 checkout 与客户工作根之外，只能由可信编排账号访问。
过期槽转入隔离但不释放：TTL 不是 worker 已退出的证据。
"""
from __future__ import annotations

import contextlib
import hashlib
import json
import re
import sqlite3
import time
from pathlib import Path

REPO_ID = 1488552932
MAX_PROJECTS = 3
SHA = re.compile(r"^[0-9a-f]{40}$")
SLUG = re.compile(r"^[a-z0-9][a-z0-9-]{0,38}[a-z0-9]$")


class Denied(RuntimeError):
    pass


def positive(value):
    return type(value) is int and value > 0


def project_key(owner_id, slug):
    if not positive(owner_id) or not isinstance(slug, str) or not SLUG.fullmatch(slug) or "--" in slug:
        raise Denied("owner numeric ID 或 slug 非法")
    return f"{owner_id}/{slug}"


class Control:
    def __init__(self, path, clock=time.time, *, create=False):
        self.path = Path(path).absolute()
        self.clock = clock
        # 父目录由运营者预先配置 ACL，不隐式创造另一个调度域。
        if not self.path.parent.is_dir():
            raise Denied('需要已存在的受信控制目录')
        for item in [self.path, *self.path.parents]:
            if item.is_symlink() or item.exists() and getattr(item.lstat(), 'st_file_attributes', 0) & 0x400:
                raise Denied('控制数据库及祖先不接受链接/reparse point')
        if not self.path.exists() and not create:
            raise Denied('共享数据库缺失；禁止静默重建并释放所有旧槽')
        initialize = create and not self.path.exists()
        mode = 'rwc' if initialize else 'rw'
        self.db = sqlite3.connect(self.path.as_uri() + '?mode=' + mode, uri=True, timeout=30, isolation_level=None)
        self.db.row_factory = sqlite3.Row
        if not initialize:
            try:
                binding = self.db.execute('SELECT repo FROM binding').fetchall()
                self.db.execute('SELECT origin_issue FROM projects LIMIT 1')
                required = {'binding', 'projects', 'grants', 'events', 'jobs', 'sequence', 'deliveries', 'chats'}
                actual = {row[0] for row in self.db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
                if not required <= actual:
                    raise sqlite3.DatabaseError('控制表缺失，禁止静默修复丢失租约')
                if self.db.execute("SELECT 1 FROM sqlite_master WHERE type='index' AND name='project_serial'").fetchone() is None:
                    raise sqlite3.DatabaseError('项目互斥索引缺失')
            except sqlite3.Error as exc:
                self.db.close()
                raise Denied('共享控制数据库 schema 损坏/旧版；禁止重建') from exc
            if len(binding) != 1 or binding[0][0] != REPO_ID:
                self.db.close()
                raise Denied('控制数据库绑定不匹配')
        self.db.execute("PRAGMA foreign_keys=ON")
        self.db.execute("PRAGMA journal_mode=WAL")
        self.db.executescript("""
          CREATE TABLE IF NOT EXISTS binding(repo INTEGER PRIMARY KEY CHECK(repo=1488552932));
          INSERT OR IGNORE INTO binding VALUES(1488552932);
          CREATE TABLE IF NOT EXISTS projects(
            key TEXT PRIMARY KEY, owner INTEGER NOT NULL, slug TEXT NOT NULL,
            directory TEXT NOT NULL UNIQUE, collaboration INTEGER NOT NULL,
            origin_issue INTEGER,
            generation INTEGER NOT NULL DEFAULT 1, auth_epoch INTEGER NOT NULL DEFAULT 1);
          CREATE TABLE IF NOT EXISTS grants(
            project TEXT NOT NULL REFERENCES projects(key), actor INTEGER NOT NULL,
            scope TEXT NOT NULL, PRIMARY KEY(project,actor,scope));
          CREATE TABLE IF NOT EXISTS events(id TEXT PRIMARY KEY, digest TEXT NOT NULL);
          CREATE TABLE IF NOT EXISTS jobs(
            id TEXT PRIMARY KEY, project TEXT NOT NULL REFERENCES projects(key),
            actor INTEGER NOT NULL, scope TEXT NOT NULL, sha TEXT NOT NULL,
            state TEXT NOT NULL DEFAULT 'queued', created REAL NOT NULL,
            fence INTEGER, worker TEXT, deadline REAL, auth_epoch INTEGER);
          CREATE UNIQUE INDEX IF NOT EXISTS project_serial ON jobs(project)
            WHERE state IN ('active','quarantined');
          CREATE TABLE IF NOT EXISTS sequence(id INTEGER PRIMARY KEY AUTOINCREMENT);
          CREATE TABLE IF NOT EXISTS deliveries(
            project TEXT PRIMARY KEY REFERENCES projects(key), generation INTEGER NOT NULL,
            data TEXT NOT NULL);
          CREATE TABLE IF NOT EXISTS chats(
            project TEXT PRIMARY KEY REFERENCES projects(key), generation INTEGER NOT NULL,
            session TEXT NOT NULL UNIQUE, workspace TEXT NOT NULL UNIQUE, path TEXT NOT NULL UNIQUE);
        """)
        if self.db.execute("SELECT repo FROM binding").fetchall()[0][0] != REPO_ID:
            raise Denied("控制数据库仓库绑定不匹配")

    def close(self):
        self.db.close()

    @contextlib.contextmanager
    def transaction(self):
        self.db.execute("BEGIN IMMEDIATE")
        try:
            yield
            self.db.execute("COMMIT")
        except BaseException:
            self.db.execute("ROLLBACK")
            raise

    def project(self, key):
        row = self.db.execute("SELECT * FROM projects WHERE key=?", (key,)).fetchone()
        if row is None:
            raise Denied("项目未受理")
        return dict(row)

    def _event(self, event_id, data):
        if not isinstance(event_id, str) or not event_id:
            raise Denied("事件 ID 缺失")
        digest = hashlib.sha256(json.dumps(data, sort_keys=True).encode()).hexdigest()
        row = self.db.execute("SELECT digest FROM events WHERE id=?", (event_id,)).fetchone()
        if row:
            if row[0] != digest:
                raise Denied("同一 API 事件被编辑或重放为不同指令；需新评论")
            return False
        self.db.execute("INSERT INTO events VALUES(?,?)", (event_id, digest))
        return True

    def register(self, owner_id, login, slug, collaboration=False, event_id=None, event_data=None):
        key = project_key(owner_id, slug)
        if not re.fullmatch(r"[A-Za-z0-9](?:[A-Za-z0-9]|-(?=[A-Za-z0-9])){0,38}", login):
            raise Denied("API login 非法")
        if type(collaboration) is not bool:
            raise Denied("多人共建必须是 boolean")
        with self.transaction():
            if event_id is not None:
                self._event(event_id, event_data)
            old = self.db.execute("SELECT * FROM projects WHERE key=?", (key,)).fetchone()
            if old:
                if event_data and old['origin_issue'] != event_data['issue']:
                    raise Denied('同项目已有原始 Issue，请使用 update，不重复 new')
                return dict(old)  # 改名不迁移目录，不借重试更改开关。
            directory = f'projects/{login}/{slug}'
            from .validator.pathcheck import validate_path
            if validate_path(directory):
                raise Denied('项目目录命中保留名/非法路径')
            if any(row[0].casefold() == directory.casefold() for row in self.db.execute('SELECT directory FROM projects')):
                raise Denied('项目目录大小写冲突；不能冒用改名前的目录')
            origin_issue = event_data['issue'] if event_data else None
            self.db.execute("INSERT INTO projects(key,owner,slug,directory,collaboration,origin_issue) VALUES(?,?,?,?,?,?)",
                            (key, owner_id, slug, f"projects/{login}/{slug}", int(collaboration), origin_issue))
        return self.project(key)

    def allowed(self, key, actor, scope):
        p = self.project(key)
        if not positive(actor) or scope not in {"update", "code-contribution"}:
            return False
        if actor == p["owner"]:
            return True
        return bool(p["collaboration"] and self.db.execute(
            "SELECT 1 FROM grants WHERE project=? AND actor=? AND scope=?", (key, actor, scope)).fetchone())

    def authorize(self, key, author, collaborator, scopes, action, event_id):
        # author 来自直接 API comment.user.id，不读公众正文中的签名、login 或 author_id。
        with self.transaction():
            p = self.project(key)
            if author != p["owner"] or not positive(author):
                raise Denied("只有项目原作者真实 API ID 可授权/撤销")
            if action not in {"grant", "revoke", "enable", "disable"}:
                raise Denied("未知授权动作")
            if action in {"grant", "revoke"}:
                if not positive(collaborator) or collaborator == author:
                    raise Denied("禁止无效 ID 与自行授权")
                if not isinstance(scopes, list) or not scopes or not set(scopes) <= {"update", "code-contribution"}:
                    raise Denied("授权范围非法")
            if action == "grant" and not p["collaboration"]:
                raise Denied("原作者尚未开启多人共建")
            if not self._event(event_id, [key, author, collaborator, scopes, action]):
                return
            if action in {"enable", "disable"}:
                self.db.execute("UPDATE projects SET collaboration=? WHERE key=?", (action == "enable", key))
                if action == "disable":
                    self.db.execute("DELETE FROM grants WHERE project=?", (key,))
            else:
                for scope in set(scopes):
                    if action == "grant":
                        self.db.execute("INSERT OR IGNORE INTO grants VALUES(?,?,?)", (key, collaborator, scope))
                    else:
                        self.db.execute("DELETE FROM grants WHERE project=? AND actor=? AND scope=?",
                                        (key, collaborator, scope))
            self.db.execute("UPDATE projects SET auth_epoch=auth_epoch+1 WHERE key=?", (key,))
            # 已运行 worker 的能力立即失效，槽仍保留至确认进程终止。
            self.db.execute("UPDATE jobs SET state='quarantined' WHERE project=? AND state='active'", (key,))

    def enqueue(self, request_id, key, actor, scope, sha):
        if not SHA.fullmatch(sha) or not isinstance(request_id, str) or not request_id:
            raise Denied("请求 ID 或固定 SHA 非法")
        with self.transaction():
            if not self.allowed(key, actor, scope):
                raise Denied("可以提议，但没有实施该项目的权限")
            old = self.db.execute("SELECT * FROM jobs WHERE id=?", (request_id,)).fetchone()
            if old:
                if (old["project"], old["actor"], old["scope"], old["sha"]) != (key, actor, scope, sha):
                    raise Denied("请求幂等键冲突")
                return dict(old)
            self.db.execute("INSERT INTO jobs(id,project,actor,scope,sha,created) VALUES(?,?,?,?,?,?)",
                            (request_id, key, actor, scope, sha, self.clock()))
        return dict(self.db.execute("SELECT * FROM jobs WHERE id=?", (request_id,)).fetchone())

    def _expire(self):
        self.db.execute("UPDATE jobs SET state='quarantined' WHERE state='active' AND deadline<=?", (self.clock(),))

    def claim(self, worker, ttl=120):
        if not isinstance(worker, str) or not worker or not 1 <= ttl <= 3600:
            raise Denied("worker 或租约时长非法")
        with self.transaction():
            self._expire()
            existing = self.db.execute("SELECT * FROM jobs WHERE worker=? AND state IN ('active','quarantined')", (worker,)).fetchone()
            if existing:
                return dict(existing) if existing["state"] == "active" else None
            # 隔离中的旧进程仍计入3槽；不依赖各会话独立数 worker。
            if self.db.execute("SELECT count(*) FROM jobs WHERE state IN ('active','quarantined')").fetchone()[0] >= MAX_PROJECTS:
                return None
            for job in self.db.execute("SELECT * FROM jobs WHERE state='queued' ORDER BY created,id").fetchall():
                if self.db.execute("SELECT 1 FROM jobs WHERE project=? AND state IN ('active','quarantined')", (job["project"],)).fetchone():
                    continue
                if not self.allowed(job["project"], job["actor"], job["scope"]):
                    self.db.execute("UPDATE jobs SET state='revoked' WHERE id=?", (job["id"],))
                    continue
                fence = self.db.execute("INSERT INTO sequence DEFAULT VALUES").lastrowid
                epoch = self.project(job["project"])["auth_epoch"]
                self.db.execute("UPDATE jobs SET state='active',worker=?,fence=?,deadline=?,auth_epoch=? WHERE id=?",
                                (worker, fence, self.clock()+ttl, epoch, job["id"]))
                return dict(self.db.execute("SELECT * FROM jobs WHERE id=?", (job["id"],)).fetchone())
            return None

    def guard(self, job_id, fence, worker):
        row = self.db.execute("SELECT * FROM jobs WHERE id=?", (job_id,)).fetchone()
        if not row or row["state"] != "active" or row["fence"] != fence or row["worker"] != worker or row["deadline"] <= self.clock():
            raise Denied("租约已过期/被隔离/旧 fencing token；禁止任何副作用")
        p = self.project(row["project"])
        if p["auth_epoch"] != row["auth_epoch"] or not self.allowed(row["project"], row["actor"], row["scope"]):
            raise Denied("授权已变化，必须停止并重新审查")
        return dict(row)

    def heartbeat(self, job_id, fence, worker, ttl=120):
        if not 1 <= ttl <= 3600:
            raise Denied("租约时长非法")
        with self.transaction():
            self.guard(job_id, fence, worker)
            self.db.execute("UPDATE jobs SET deadline=? WHERE id=?", (self.clock()+ttl, job_id))

    def settle(self, job_id, fence, worker, receipt):
        """仅可信 supervisor 可调用；receipt 必须为 exact worker 的已终止 API 回执。

        本函数不能证明外部进程退出。调用方必须通过受信 Orca adapter 核实，
        不能把公众提供的 JSON、超时或 unverifiable 当回执。
        """
        with self.transaction():
            row = self.db.execute("SELECT * FROM jobs WHERE id=?", (job_id,)).fetchone()
            if not row or row["fence"] != fence or row["worker"] != worker:
                raise Denied("旧 worker 不能释放其他租约")
            if receipt != {"worker": worker, "exact": True, "terminated": True}:
                raise Denied("无确证退出回执；保留占槽")
            self.db.execute("UPDATE jobs SET state='settled' WHERE id=?", (job_id,))

    def begin_iteration(self, key):
        with self.transaction():
            self.project(key)
            if self.db.execute("SELECT 1 FROM jobs WHERE project=? AND state IN ('queued','active','quarantined')", (key,)).fetchone():
                raise Denied("旧请求/worker 未结束，不得开始新迭代")
            self.db.execute("UPDATE projects SET generation=generation+1 WHERE key=?", (key,))
            self.db.execute("DELETE FROM chats WHERE project=?", (key,))
            # 保留旧交付审计；generation 校验使旧清理任务立即失效。
        return self.project(key)["generation"]

    def bind_chat(self, key, receipt, workspace, path, *, lease=None):
        with self.transaction():
            if lease is not None:
                job = self.guard(**lease)
                if job['project'] != key:
                    raise Denied('租约不属于待绑定项目')
            p = self.project(key)
            launch = receipt.get("launch", {})
            if receipt.get("surface") != "chat" or receipt.get("agent") != "claude" or not receipt.get("sessionId"):
                raise Denied("必须为真实 Claude 聊天回执，不能用 terminal 冒充")
            if launch.get("model") != "group/xingchi-gpt6[1m]" or launch.get("effort") not in {"high", "xhigh", "max"}:
                raise Denied("模型路由或 effort 不匹配")
            old = self.db.execute("SELECT * FROM chats WHERE project=?", (key,)).fetchone()
            values = (key, p["generation"], receipt["sessionId"], workspace, str(Path(path).absolute()))
            if old:
                if tuple(old) != values:
                    raise Denied("同项目已有聊天，禁止重复启动")
            else:
                self.db.execute("INSERT INTO chats VALUES(?,?,?,?,?)", values)

    def export_registry(self):
        projects = []
        for row in self.db.execute("SELECT * FROM projects ORDER BY key"):
            p = dict(row)
            collaborators = {}
            for grant in self.db.execute("SELECT actor,scope FROM grants WHERE project=?", (p["key"],)):
                collaborators.setdefault(grant["actor"], []).append(grant["scope"])
            projects.append({"owner_id": p["owner"], "slug": p["slug"], "directory": p["directory"],
                             "collaboration_enabled": bool(p["collaboration"]),
                             "collaborators": [{"id": uid, "scopes": scopes} for uid, scopes in collaborators.items()]})
        return {"schema_version": 1, "projects": projects}
