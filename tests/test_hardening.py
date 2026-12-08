"""独立复核发现的边界回归；不执行公众代码。"""
import copy
import json
import tempfile
import unittest
from pathlib import Path

from tools.control import Control, Denied
from tools.gateway import api_request, api_pull_request
from tools.project_io import source_zip
from tools.requests import extract, validate
from tools.validator.changecheck import evaluate
from tools.validator.pathcheck import validate_path
from test_changecheck import POLICY, IDENTITIES, REGISTRY, payload
from test_control import FakeAPI, request


class TestStaticHardening(unittest.TestCase):
    def test_bad_shape_rejected_without_crash(self):
        for override in [dict(repository=[]), dict(head=[]), dict(limits=[]), dict(files='bad')]:
            self.assertEqual(evaluate(dict(payload(), **override), POLICY, IDENTITIES, REGISTRY).decision, 'REJECT')
    def test_sha_required(self):
        data = payload()
        del data['head']
        self.assertEqual(evaluate(data, POLICY, IDENTITIES, REGISTRY).decision, 'REJECT')
    def test_maintainer_cannot_rename_client_file_into_tools(self):
        data = payload(author=dict(id=99, login='bob'), files=[dict(
            path='tools/taken.py', previous_path='projects/alice/hello/private.py', status='renamed', mode='100644')])
        self.assertEqual(evaluate(data, POLICY, IDENTITIES, REGISTRY).decision, 'REJECT')
    def test_full_tree_directory_case_collision(self):
        data = payload()
        data['tree_entries'] = [dict(path='projects/alice/hello/src/a.py',mode='100644'),
                                dict(path='projects/alice/hello/Src/b.py',mode='100644')]
        self.assertEqual(evaluate(data, POLICY, IDENTITIES, REGISTRY).decision, 'REJECT')
    def test_windows_ads_and_reserved_alias(self):
        for path in ['projects/alice/hello/file:stream', 'projects/alice/hello/COM¹.txt', 'projects/alice/hello/a?']:
            self.assertTrue(validate_path(path))
    def test_source_zip_build_template_each_platform(self):
        from tools.scaffold import scaffold
        with tempfile.TemporaryDirectory() as tmp:
            for platform in ['web', 'go', 'python']:
                path = scaffold('alice', platform, platform, 1, repo_root=Path(tmp))
                files = {p.relative_to(path).as_posix(): p.read_bytes() for p in path.rglob('*') if p.is_file()}
                self.assertTrue(source_zip(files, 1, platform, '1.0.0', 'a'*40)['data'])
    def test_documented_json_examples_match_parser(self):
        root = Path(__file__).resolve().parents[1]
        text = (root/'README.md').read_text(encoding='utf-8')
        blocks = text.split('```json\n')[1:]
        self.assertEqual(len(blocks), 5)
        for block in blocks:
            validate(extract(block.split('```',1)[0]))
        for name in ['new-wish.yml', 'update-request.yml', 'collaboration.yml']:
            text = (root/'.github/ISSUE_TEMPLATE'/name).read_text(encoding='utf-8')
            raw = text.split('      value: |\n')[-1].split('    validations:')[0]
            raw = '\n'.join(line[8:] for line in raw.splitlines())
            validate(extract(raw))


class TestPersistentBoundary(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.path = Path(self.tmp.name)/'state.sqlite'
        self.c = Control(self.path, create=True)
        self.key = self.c.register(1,'alice','demo',True)['key']
    def tearDown(self):
        self.c.close()
        self.tmp.cleanup()
    def test_missing_database_never_recreated(self):
        missing = Path(self.tmp.name)/'missing.sqlite'
        with self.assertRaises(Denied):
            Control(missing)
        self.assertFalse(missing.exists())
    def test_existing_corrupt_database_not_reinitialized(self):
        corrupt = Path(self.tmp.name)/'corrupt.sqlite'
        corrupt.write_bytes(b'')
        with self.assertRaises(Denied):
            Control(corrupt, create=True)
    def test_missing_control_table_never_repaired(self):
        self.c.db.execute('DROP TABLE jobs')
        with self.assertRaises(Denied):
            Control(self.path)
    def test_edited_update_requires_new_comment(self):
        api = FakeAPI(request())
        api_request(self.c,api,3)
        api.issue['body'] = json.dumps(request(change='另一需求'))
        with self.assertRaises(Denied):
            api_request(self.c,api,3)
    def test_malformed_request_types_fail_closed(self):
        for data in [request(type=[]),request('new',template=[]),request('collaboration',scopes=[[]])]:
            with self.assertRaises(Denied):
                validate(data)
    def test_case_alias_registration_refused(self):
        with self.assertRaises(Denied):
            self.c.register(2,'Alice','demo')
    def test_crash_reopen_preserves_slot(self):
        self.c.enqueue('job',self.key,1,'update','a'*40)
        job = self.c.claim('worker')
        other = Control(self.path)
        try:
            self.assertEqual(other.claim('worker')['fence'], job['fence'])
            self.assertIsNone(other.claim('duplicate-project'))
        finally:
            other.close()
    def test_new_issue_registration_and_original_issue_binding(self):
        api = FakeAPI(request('new', owner_id=3, project='tool', issue=0), actor=3)
        result = api_request(self.c,api,3)
        self.assertEqual(result['project'], '3/tool')
        update = FakeAPI(request(owner_id=3, project='tool', issue=999),actor=3)
        with self.assertRaises(Denied):
            api_request(self.c,update,3)
    def test_pr_request_requires_actual_api_actor_and_original_issue(self):
        self.c.db.execute('UPDATE projects SET origin_issue=3 WHERE key=?',(self.key,))
        pr = dict(number=5,state='open',base=dict(ref='main',repo=dict(id=1488552932)),
                  head=dict(sha='a'*40),user=dict(id=2,type='User'),
                  body=json.dumps(request('code-contribution')))
        class API:
            def verify(self): pass
            def get(self,resource): return pr
        self.assertEqual(api_pull_request(self.c,API(),5)['status'],'proposal-only')
        self.c.authorize(self.key,1,2,['code-contribution'],'grant','grant')
        self.assertEqual(api_pull_request(self.c,API(),5)['status'],'authorized-request')
        self.c.authorize(self.key,1,2,['code-contribution'],'revoke','revoke')
        self.assertEqual(api_pull_request(self.c,API(),5)['status'],'proposal-only')
