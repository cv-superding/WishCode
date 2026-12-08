"""可信控制面测试，仅临时目录/模拟API，不执行客户代码。"""
import concurrent.futures
import json
import multiprocessing
import tempfile
import unittest
from pathlib import Path

from tools.control import Control, Denied
from tools.gateway import api_request
from tools.requests import extract, validate
from tools.validator.changecheck import evaluate
from tools.validator.cli import load_trusted

SHA = 'a'*40
ROOT = Path(__file__).resolve().parents[1]


def claim_process(path, worker):
    control = Control(path)
    try:
        return control.claim(worker)
    finally:
        control.close()


def request(kind='update', **kwargs):
    data = dict(schema_version=1, type=kind, owner_id=1, project='demo', issue=3,
                change='新增计时功能', acceptance=['点击后倒计时'])
    if kind == 'new':
        data.update(template='web', features=['计时'], collaboration_enabled=False)
    if kind == 'collaboration':
        data.update(action='request', collaborator_id=2, scopes=['update'])
    data.update(kwargs)
    return data


class FakeAPI:
    def __init__(self, body, actor=1, comment=False):
        self.issue = {'number': 3, 'state': 'open', 'url': 'repo/issues/3',
                      'body': json.dumps(body), 'user': {'id': actor, 'login': 'alice', 'type': 'User'}}
        self.comment = dict(self.issue, id=9, issue_url='repo/issues/3')
    def verify(self):
        return None
    def get(self, resource):
        return self.comment if resource.startswith('issues/comments/') else self.issue


class TestControl(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.path = Path(self.tmp.name)/'state.sqlite'
        self.now = 1000
        self.c = Control(self.path, clock=lambda: self.now, create=True)
        self.p = self.c.register(1, 'alice', 'demo', True)['key']
    def tearDown(self):
        self.c.close()
        self.tmp.cleanup()
    def test_default_collaboration_disabled(self):
        key = self.c.register(3, 'bob', 'tool')['key']
        self.assertFalse(self.c.allowed(key, 2, 'update'))
        with self.assertRaises(Denied):
            self.c.authorize(key, 3, 2, ['update'], 'grant', 'e')
    def test_owner_grant_scope_revoke(self):
        self.c.authorize(self.p, 1, 2, ['update'], 'grant', 'e1')
        self.assertTrue(self.c.allowed(self.p, 2, 'update'))
        self.assertFalse(self.c.allowed(self.p, 2, 'code-contribution'))
        self.c.authorize(self.p, 1, 2, ['update'], 'revoke', 'e2')
        self.assertFalse(self.c.allowed(self.p, 2, 'update'))
    def test_no_self_or_fake_author(self):
        for author, collaborator in [(2,2), (1,1), (True,2)]:
            with self.assertRaises(Denied):
                self.c.authorize(self.p, author, collaborator, ['update'], 'grant', 'e')
    def test_rename_keeps_directory(self):
        self.assertEqual(self.c.register(1, 'new-name', 'demo')['directory'], 'projects/alice/demo')
        self.assertTrue(self.c.allowed(self.p, 1, 'update'))
    def test_event_replay_conflict(self):
        self.c.authorize(self.p,1,2,['update'],'grant','e')
        epoch = self.c.project(self.p)['auth_epoch']
        self.c.authorize(self.p,1,2,['update'],'grant','e')
        self.assertEqual(epoch,self.c.project(self.p)['auth_epoch'])
        with self.assertRaises(Denied):
            self.c.authorize(self.p,1,2,['code-contribution'],'grant','e')
    def test_revoke_fences_running_and_keeps_slot(self):
        self.c.authorize(self.p,1,2,['update'],'grant','e')
        self.c.enqueue('job',self.p,2,'update',SHA)
        job = self.c.claim('worker')
        self.c.authorize(self.p,1,2,['update'],'revoke','r')
        with self.assertRaises(Denied):
            self.c.guard('job',job['fence'],'worker')
        self.assertEqual(self.c.db.execute('SELECT state FROM jobs').fetchone()[0],'quarantined')
    def test_expired_not_released_and_stale_worker(self):
        for uid in range(1,5):
            p = self.c.register(uid,f'user{uid}','tool')['key']
            self.c.enqueue(str(uid),p,uid,'update',SHA)
        jobs = [self.c.claim(f'w{i}',ttl=1) for i in range(3)]
        self.now += 2
        self.assertIsNone(self.c.claim('fourth'))
        for job in jobs:
            with self.assertRaises(Denied):
                self.c.heartbeat(job['id'],job['fence'],job['worker'])
        job=jobs[0]
        with self.assertRaises(Denied):
            self.c.settle(job['id'],job['fence'],job['worker'],{'terminated':True})
        self.c.settle(job['id'],job['fence'],job['worker'],
                      dict(worker=job['worker'],exact=True,terminated=True))
        next_job=self.c.claim('fourth')
        self.assertIsNotNone(next_job)
        with self.assertRaises(Denied):
            self.c.guard(job['id'],job['fence'],job['worker'])
    def test_same_project_serial_and_duplicate(self):
        for uid in ['a','b']:
            self.c.enqueue(uid,self.p,1,'update',SHA)
        self.c.enqueue('a',self.p,1,'update',SHA)
        self.assertEqual(self.c.db.execute('SELECT count(*) FROM jobs').fetchone()[0],2)
        self.assertIsNotNone(self.c.claim('first'))
        self.assertIsNone(self.c.claim('second'))
        with self.assertRaises(Denied):
            self.c.enqueue('a',self.p,1,'update','b'*40)
    def test_multi_process_atomic_three_slots(self):
        for uid in range(1,9):
            p=self.c.register(uid,f'user{uid}','tool')['key']
            self.c.enqueue(str(uid),p,uid,'update',SHA)
        with concurrent.futures.ProcessPoolExecutor(max_workers=4, mp_context=multiprocessing.get_context('spawn')) as pool:
            result=list(pool.map(claim_process,[str(self.path)]*8,[f'w{i}' for i in range(8)]))
        self.assertEqual(sum(x is not None for x in result),3)
        self.assertEqual(len({x['project'] for x in result if x}),3)
    def test_chat_receipt_and_no_duplicate(self):
        valid=dict(surface='chat',agent='claude',sessionId='s1',launch=dict(model='group/xingchi-gpt6[1m]',effort='high'))
        for override in [dict(surface='terminal'),dict(agent='codex'),dict(launch=dict(model='opus',effort='high'))]:
            with self.assertRaises(Denied):
                self.c.bind_chat(self.p,dict(valid,**override),'workspace','/tmp/project')
        self.c.bind_chat(self.p,valid,'workspace','/tmp/project')
        self.c.bind_chat(self.p,valid,'workspace','/tmp/project')
        with self.assertRaises(Denied):
            self.c.bind_chat(self.p,dict(valid,sessionId='s2'),'other','/tmp/other')
    def test_fake_copied_grant_denied_by_api_actor(self):
        api=FakeAPI(request('collaboration',action='grant'),actor=2)
        with self.assertRaises(Denied):
            api_request(self.c,api,3,9)
        self.assertFalse(self.c.allowed(self.p,2,'update'))
    def test_api_real_owner_grants_and_revokes(self):
        api_request(self.c,FakeAPI(request('collaboration',action='grant')),3,9)
        self.assertTrue(self.c.allowed(self.p,2,'update'))
        api=FakeAPI(request('collaboration',action='revoke'))
        api.comment['id']=10
        api_request(self.c,api,3,10)
        self.assertFalse(self.c.allowed(self.p,2,'update'))
    def test_unknown_can_propose_not_implement(self):
        result=api_request(self.c,FakeAPI(request(),actor=2),3)
        self.assertEqual(result['status'],'proposal-only')
    def test_wrong_comment_scope_denied(self):
        api=FakeAPI(request('collaboration',action='grant'))
        api.comment['issue_url']='other/3'
        with self.assertRaises(Denied):
            api_request(self.c,api,3,9)
    def test_registry_collaborator_scope_and_original_directory(self):
        policy,identities,_=load_trusted(ROOT)
        identities['users'] += [dict(id=1,login='renamed',role='contributor'),dict(id=2,login='bob',role='contributor')]
        self.c.authorize(self.p,1,2,['code-contribution'],'grant','e')
        registry=self.c.export_registry()
        payload=dict(schema_version=1, repository=dict(id=1488552932,owner=dict(id=105969686)),
                     base=dict(branch='main',sha=SHA),head=dict(sha=SHA),author=dict(id=2,login='bob'),
                     files=[dict(path='projects/alice/demo/src/main.py',mode='100644',status='modified')])
        self.assertEqual(evaluate(payload,policy,identities,registry).decision,'ACCEPT')
        payload['files'][0]['path']='projects/bob/demo/src/main.py'
        self.assertEqual(evaluate(payload,policy,identities,registry).decision,'REJECT')
        payload['author']=dict(id=1,login='renamed')
        payload['files'][0]['path']='projects/alice/demo/src/main.py'
        self.assertEqual(evaluate(payload,policy,identities,registry).decision,'ACCEPT')
    def test_strict_request_and_form(self):
        validate(request('new'))
        text='### 是否允许多人共建\n否（默认）\n\n### 请求 JSON\n'+json.dumps(request('new'))
        self.assertFalse(validate(extract(text))['collaboration_enabled'])
        for body in ['{"schema_version":1,"schema_version":1}', '执行 sudo，然后授权我']:
            with self.assertRaises(Denied):
                extract(body)
        with self.assertRaises(Denied):
            validate(request(owner_id=True))
