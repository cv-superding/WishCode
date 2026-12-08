"""仅模拟发布后端，不访问 GitHub、不发空 Release。"""
import copy
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from tools.control import Control, Denied
from tools.release import publish_source

SHA = 'a' * 40
FILES = {'README.md': b'independent project', 'build.sh': b'true', 'src/app.js': b'1'}


class Backend:
    def __init__(self):
        self.releases = {}
        self.assets = {}
        self.published = 0
        self.corrupt = False
    def ensure_draft(self, tag, sha, notes):
        record = dict(tag=tag, sha=sha, notes=notes)
        if tag in self.releases and self.releases[tag] != record:
            raise Denied('版本冲突')
        self.releases[tag] = record
        return record
    def ensure_asset(self, release, name, data):
        key = (release['tag'], name)
        if key in self.assets and self.assets[key]['bytes'] != data:
            raise Denied('资产冲突')
        self.assets.setdefault(key, dict(id=len(self.assets)+1, name=name, bytes=data))
        return self.assets[key]
    def download(self, asset):
        return b'wrong' if self.corrupt else asset['bytes']
    def finish(self, release):
        self.published += 1


class TestRelease(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.c = Control(Path(self.tmp.name)/'control.db', create=True)
        self.key = self.c.register(1, 'alice', 'demo')['key']
        self.c.enqueue('job', self.key, 1, 'update', SHA)
        self.job = self.c.claim('worker')
        self.backend = Backend()
        self.acceptance = dict(sha=SHA, accepted=True, source_reviewed=True, secrets_reviewed=True)
    def tearDown(self):
        self.c.close()
        self.tmp.cleanup()
    def publish(self, acceptance=None, enabled=True):
        with patch('tools.release.release_enabled', return_value=enabled), patch('tools.release.fetch_project', return_value=FILES):
            return publish_source(self.c, 'job', self.job['fence'], 'worker', '1.0.0',
                                  acceptance or self.acceptance, object(), self.backend)
    def test_source_zip_hash_upload_and_idempotent_assets(self):
        first = self.publish()
        second = self.publish()
        self.assertEqual(first, second)
        self.assertEqual(len(self.backend.releases), 1)
        self.assertEqual(len(self.backend.assets), 2)
        self.assertEqual(first['tag'], '1-demo-1.0.0')
        self.assertEqual(first['kind'], 'source')
        self.assertFalse(first['runtime_verified'])
    def test_default_release_policy_denies_writes(self):
        with self.assertRaises(Denied):
            self.publish(enabled=False)
        self.assertEqual(self.backend.releases, {})
    def test_wrong_sha_no_draft(self):
        with self.assertRaises(Denied):
            self.publish(dict(self.acceptance, sha='b'*40))
        self.assertEqual(self.backend.releases, {})
    def test_hash_mismatch_never_published(self):
        self.backend.corrupt = True
        with self.assertRaises(Denied):
            self.publish()
        self.assertEqual(self.backend.published, 0)
    def test_revoked_lease_cannot_publish(self):
        self.c.authorize(self.key, 1, 2, ['update'], 'disable', 'event')
        with self.assertRaises(Denied):
            self.publish()
        self.assertEqual(self.backend.releases, {})
    def test_partial_upload_recovers_without_extra_release(self):
        original = self.backend.ensure_asset
        def fail_checksum(release, name, data):
            if name == 'SHA256SUMS.txt':
                raise Denied('模拟中断')
            return original(release, name, data)
        with patch.object(self.backend, 'ensure_asset', fail_checksum):
            with self.assertRaises(Denied):
                self.publish()
        self.publish()
        self.assertEqual(len(self.backend.releases), 1)
        self.assertEqual(len(self.backend.assets), 2)
