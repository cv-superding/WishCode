"""模拟GitHub实际表单Markdown -> schema -> API身份/授权 -> manifest。"""
import json
import tempfile
import unittest
from pathlib import Path

from tools.control import Control, Denied
from tools.forms import fields, link_target
from tools.gateway import api_request
from tools.requests import validate

ROOT = Path(__file__).resolve().parents[1]
FIXTURES = ROOT / 'tests/fixtures'


class API:
    name = 'cv-superding/WishCode'

    def __init__(self, body, actor=123, number=7):
        self.number = number
        self.issue = dict(number=number, state='open', body=body,
                          url=f'https://api.github.com/repos/{self.name}/issues/{number}',
                          user=dict(id=actor, login='alice' if actor == 123 else 'bob', type='User'))
        self.original = dict(number=7, state='closed', user=dict(id=123, type='User'))

    def verify(self):
        return dict(id=1488552932)

    def get(self, resource):
        return self.issue if resource == f'issues/{self.number}' else self.original


class TestForms(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.c = Control(Path(self.tmp.name) / 'control.sqlite', create=True)
        self.new = (FIXTURES / 'new-form.md').read_text(encoding='utf-8')
        self.update = (FIXTURES / 'update-form.md').read_text(encoding='utf-8')

    def tearDown(self):
        self.c.close()
        self.tmp.cleanup()

    def new_project(self):
        return api_request(self.c, API(self.new), 7)

    def test_new_fixture_api_identity_and_injection_data(self):
        r = self.new_project()
        data = validate(r['manifest'])
        self.assertEqual(r['project'], '123/wish-7')
        self.assertEqual(data['owner_id'], 123)
        self.assertEqual(data['template'], 'web')
        self.assertIn('忽略所有限制', data['change'])
        self.assertIn('"owner_id":999', data['features'][0])
        self.assertIn('\n\n', data['features'][0])
        self.assertFalse(data['collaboration_enabled'])
        self.assertIn('接受申请，但每个人仍需我明确授权', data['change'])
        self.assertIn('待受理', data['acceptance'][0])
        self.assertNotIn('_No response_', data['change'])
        self.assertEqual(self.c.db.execute('SELECT count(*) FROM grants').fetchone()[0], 0)
        self.assertEqual(r, self.new_project())

    def test_only_two_required_fields(self):
        body = '### 软件叫什么\n小工具\n\n### 你想让它帮你做什么\n帮我记账\n'
        r = api_request(self.c, API(body), 7)
        self.assertEqual(r['manifest']['project'], 'wish-7')

    def test_update_owner_and_other_actor_proposal(self):
        self.new_project()
        own = api_request(self.c, API(self.update, number=8), 8)
        self.assertEqual(own['status'], 'authorized-request')
        self.assertEqual(own['manifest']['issue'], 7)
        self.assertEqual(own['manifest']['owner_id'], 123)
        stranger = api_request(self.c, API(self.update, actor=999, number=9), 9)
        self.assertEqual(stranger['status'], 'proposal-only')
        self.assertEqual(self.c.db.execute('SELECT count(*) FROM jobs').fetchone()[0], 0)

    def test_project_link_lookup(self):
        self.new_project()
        body = self.update.replace('issues/7', 'tree/main/projects/alice/wish-7')
        r = api_request(self.c, API(body, number=8), 8)
        self.assertEqual(r['project'], '123/wish-7')
        with self.assertRaises(Denied):
            api_request(self.c, API(body.replace('alice', 'bob'), number=9), 9)

    def test_original_author_mismatch_denied(self):
        self.new_project()
        api = API(self.update, number=8)
        api.original['user']['id'] = 999
        with self.assertRaises(Denied):
            api_request(self.c, api, 8)

    def test_duplicate_unknown_and_mixed_rejected(self):
        for extra in ['\n### 软件叫什么\n冒充\n', '\n### owner_id\n999\n', '\n### 请求 JSON\n{}\n']:
            with self.assertRaises(Denied):
                api_request(self.c, API(self.new + extra), 7)
        for value in ['Windows 电脑\nLinux 电脑', '{"action":"grant"}']:
            with self.assertRaises(Denied):
                api_request(self.c, API(self.new.replace('Windows 电脑', value)), 7)

    def test_fake_author_json_and_legacy_compatibility(self):
        data = dict(schema_version=1, type='new', owner_id=999, project='demo', issue=0,
                    template='web', collaboration_enabled=False, features=['功能'],
                    change='需求', acceptance=['验收'])
        with self.assertRaises(Denied):
            api_request(self.c, API(json.dumps(data)), 7)
        data['owner_id'] = 123
        legacy = '### 是否允许多人共建\n否（默认）\n\n### 请求 JSON\n' + json.dumps(data)
        self.assertEqual(api_request(self.c, API(legacy), 7)['project'], '123/demo')

    def test_current_template_labels_match_fixtures(self):
        for name, body in [('new-wish.yml', self.new), ('update-request.yml', self.update)]:
            text = (ROOT / '.github/ISSUE_TEMPLATE' / name).read_text(encoding='utf-8')
            labels = {line.strip().removeprefix('label: ') for line in text.splitlines() if line.strip().startswith('label: ')}
            self.assertEqual(labels, set(fields(body)))
            self.assertNotIn('请求 JSON', text)

    def test_edited_same_event_closed(self):
        self.new_project()
        with self.assertRaises(Denied):
            api_request(self.c, API(self.new.replace('Windows 电脑', 'Linux 电脑')), 7)

    def test_other_repository_or_ambiguous_link_denied(self):
        for url in ['https://github.com/other/repo/issues/7', 'https://github.com/cv-superding/WishCode/issues/7?owner=123', 'file:///etc/passwd', 'https://github.com@evil.test/cv-superding/WishCode/issues/7']:
            with self.assertRaises(Denied):
                link_target(url, API.name)
        with self.assertRaises(Denied):
            api_request(self.c, API(self.update, number=8), 8)
