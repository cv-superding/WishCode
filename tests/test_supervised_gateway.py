"""监督入口测试：模拟API与独占临时控制根，不执行客户代码。"""
import contextlib
import copy
import io
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from tools.control import Control, Denied
from tools import gateway

OWNER = 105969686
SHA = 'a' * 40


class OwnerAPI:
    name = 'cv-superding/WishCode'

    def __init__(self):
        self.issue = dict(number=2, id=6873474122, state='open',
                          url=f'https://api.github.com/repos/{self.name}/issues/2',
                          html_url=f'https://github.com/{self.name}/issues/2',
                          title='官方演示', body='## 功能需求\n1. 贪吃蛇\n',
                          updated_at='2026-12-08T14:39:39Z',
                          user=dict(id=OWNER, login='cv-superding', type='User'))

    def verify(self):
        return dict(id=1488552932, owner=dict(id=OWNER))

    def get(self, resource):
        return dict(sha=SHA) if resource.startswith('git/commits/') else self.issue

    def manifest(self):
        source = {key: self.issue[key] for key in
                  ['number', 'id', 'url', 'html_url', 'title', 'body', 'updated_at']}
        source['author_id'] = OWNER
        return dict(schema_version=1, repository_id=1488552932, source=source,
                    request=dict(schema_version=1, type='new', owner_id=OWNER,
                                 project='snake-demo', issue=2, change='静态源码演示',
                                 acceptance=['静态审查'], template='web', features=['蛇'],
                                 collaboration_enabled=False))


class TestSupervisedGateway(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.db = self.root / 'state.sqlite3'
        self.c = Control(self.db, create=True)
        self.api = OwnerAPI()

    def tearDown(self):
        self.c.close()
        self.tmp.cleanup()

    def test_owner_markdown_keeps_origin_and_no_grants(self):
        m = self.api.manifest()
        result = gateway.owner_manifest_request(self.c, self.api, m)
        self.assertEqual(result['request_id'], '1488552932:issue:2')
        p = self.c.project('105969686/snake-demo')
        self.assertEqual(p['origin_issue'], 2)
        self.assertEqual(p['directory'], 'projects/cv-superding/snake-demo')
        self.assertFalse(p['collaboration'])
        self.assertFalse(self.c.allowed(p['key'], 2, 'update'))
        self.assertEqual(result, gateway.owner_manifest_request(self.c, self.api, m))
        changed = copy.deepcopy(m)
        changed['request']['features'] = ['偷换']
        with self.assertRaises(Denied):
            gateway.owner_manifest_request(self.c, self.api, changed)

    def test_changed_source_nonowner_and_grants_denied(self):
        for mutate in ['source', 'actor', 'collaboration', 'url']:
            api = OwnerAPI()
            m = api.manifest()
            if mutate == 'source':
                api.issue['body'] += '改动'
            elif mutate == 'actor':
                api.issue['user']['id'] = 3
                m['source']['author_id'] = 3
                m['request']['owner_id'] = 3
            elif mutate == 'collaboration':
                m['request']['collaboration_enabled'] = True
            else:
                api.issue['url'] = m['source']['url'] = 'https://other/issues/2'
            with self.assertRaises(Denied):
                gateway.owner_manifest_request(self.c, api, m)
        self.assertEqual(self.c.db.execute('SELECT count(*) FROM projects').fetchone()[0], 0)

    def test_unsupervised_cli_fails_before_database(self):
        for argv in [['init'], ['ingest', '--issue', '2'], ['claim', '--worker', 'w']]:
            with patch.object(gateway, 'Control') as constructor, contextlib.redirect_stderr(io.StringIO()):
                self.assertEqual(gateway.main(argv), 1)
                constructor.assert_not_called()

    def test_manifest_cli_enqueue_claim_heartbeat(self):
        (self.root / 'manifests').mkdir()
        (self.root / 'manifests' / 'snake.json').write_text(json.dumps(self.api.manifest()), encoding='utf-8')
        self.c.close()
        with patch.object(gateway, 'CONTROL_ROOT', self.root), patch.object(gateway, 'DATABASE', self.db), patch.object(gateway, 'GitHub', return_value=self.api), contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(gateway.main(['--supervised', 'enqueue', '--issue', '2', '--manifest', 'snake.json', '--sha', SHA]), 0)
            self.assertEqual(gateway.main(['--supervised', 'claim', '--worker', 'launch1', '--ttl', '3600']), 0)
            self.assertEqual(gateway.main(['--supervised', 'heartbeat', '--job', '1488552932:issue:2', '--worker', 'launch1', '--fence', '1', '--ttl', '3600']), 0)
        self.c = Control(self.db)
        self.c.guard('1488552932:issue:2', 1, 'launch1')

    def test_chat_binding_checks_lease_inside_transaction(self):
        gateway.owner_manifest_request(self.c, self.api, self.api.manifest())
        key = '105969686/snake-demo'
        self.c.enqueue('job', key, OWNER, 'update', SHA)
        job = self.c.claim('worker')
        receipt = dict(surface='chat', agent='claude', sessionId='real-session',
                       launch=dict(model='group/xingchi-gpt6[1m]', effort='high'))
        lease = dict(job_id='job', fence=job['fence'], worker='worker')
        self.c.bind_chat(key, receipt, 'workspace', str(self.root), lease=lease)
        with self.assertRaises(Denied):
            self.c.bind_chat(key, receipt, 'workspace', str(self.root), lease=dict(lease, fence=0))

    def test_init_once_marker_and_existing_database_denied(self):
        root = self.root / 'first'
        database = root / 'state.sqlite3'
        with patch.object(gateway, 'CONTROL_ROOT', root), patch.object(gateway, 'DATABASE', database), contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(gateway.main(['--supervised', 'init']), 0)
            self.assertTrue((root / 'initialization-attempt.json').is_file())
            self.assertEqual(gateway.main(['--supervised', 'init']), 1)
            # 仅测试自建无租约临时库丢失；marker使它不能静默重建。
            database.unlink()
            self.assertEqual(gateway.main(['--supervised', 'init']), 1)
            self.assertFalse(database.exists())

    def test_manifest_traversal_rejected(self):
        with patch.object(gateway, 'CONTROL_ROOT', self.root):
            for name in ['../snake.json', '/tmp/snake.json', 's\\snake.json']:
                with self.assertRaises(Denied):
                    gateway.load_manifest(name)
