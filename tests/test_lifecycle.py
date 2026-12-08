import base64
import hashlib
import io
import json
import os
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch

from tools.control import Control, Denied
from tools.lifecycle import record_delivery, cleanup, inventory, bind_wait
from tools.project_io import source_zip, fetch_project, restore

SHA='a'*40


class TestProjectIO(unittest.TestCase):
    def test_source_zip_independent_deterministic_filtered(self):
        files={'README.md':b'readme','build.sh':b'build', 'src/main.py':b'print(1)',
               'node_modules/x':b'dep', 'logs/a.log':b'log','secret.pem':b'key'}
        a=source_zip(files,1,'demo','1.0.0',SHA)
        self.assertEqual(a['data'],source_zip(files,1,'demo','1.0.0',SHA)['data'])
        self.assertEqual(a['sha256'],hashlib.sha256(a['data']).hexdigest())
        self.assertFalse(a['runtime_verified'])
        with zipfile.ZipFile(io.BytesIO(a['data'])) as archive:
            self.assertEqual(len(archive.namelist()),3)
            self.assertTrue(all(p.startswith('1-demo-1.0.0/') for p in archive.namelist()))
    def test_secret_path_and_missing_build_rejected(self):
        for files in [{'README.md':b'x'}, {'README.md':b'x','build.sh':b'x','../outside':b'x'},
                      {'README.md':b'x','build.sh':b'x','x.txt':b'-----BEGIN PRIVATE KEY-----'}]:
            with self.assertRaises(Denied):
                source_zip(files,1,'demo','1.0.0',SHA)
    def test_restore_no_existing_or_traversal(self):
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(Denied):
                restore({'README.md':b'x'},tmp)
            with self.assertRaises(Denied):
                restore({'../outside':b'x'},Path(tmp)/'new')
            self.assertFalse((Path(tmp)/'outside').exists())
    def test_fixed_sha_only_target_blobs(self):
        content=b'hello'
        blob_sha=hashlib.sha1(b'blob 5\0'+content).hexdigest()
        tree_shas=[str(i)*40 for i in range(1,5)]
        calls=[]
        class API:
            def verify(self): pass
            def get(self,resource):
                calls.append(resource)
                if resource==f'git/commits/{SHA}':
                    return dict(sha=SHA,tree=dict(sha=tree_shas[0]))
                if resource.startswith('git/blobs/'):
                    return dict(sha=blob_sha,size=5,encoding='base64',content=base64.b64encode(content).decode())
                cursor=resource.split('/')[-1]
                index=tree_shas.index(cursor)
                name=['projects','alice','demo','README.md'][index]
                return dict(sha=cursor,tree=[dict(path=name,type='tree' if index<3 else 'blob',mode='040000' if index<3 else '100644',
                                                sha=tree_shas[index+1] if index<3 else blob_sha,size=5)])
        files=fetch_project(API(),SHA,'projects/alice/demo')
        self.assertEqual(files,{'README.md':content})
        self.assertEqual(sum('blobs' in c for c in calls),1)
        with self.assertRaises(Denied):
            fetch_project(API(),'main','projects/alice/demo')


class TestLifecycle(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.root=Path(self.tmp.name)/'clients'
        self.root.mkdir(mode=0o700)
        self.path=self.root/'owner1-demo-g1'
        self.path.mkdir()
        (self.path/'README.md').write_text('delivered')
        self.now=1000
        self.c=Control(Path(self.tmp.name)/'control.sqlite',clock=lambda:self.now,create=True)
        self.key=self.c.register(1,'alice','demo')['key']
        receipt=dict(surface='chat',agent='claude',sessionId='s',launch=dict(model='group/xingchi-gpt6[1m]',effort='high'))
        self.c.bind_chat(self.key,receipt,'workspace',self.path)
        self.evidence=dict(sha=SHA,remote_commit=SHA,accepted=True,source_review_sha=SHA,
                           assets=[dict(id=10,sha256='f'*64,downloaded_sha256='f'*64)],
                           uploaded_inventory=inventory(self.path))
        self.delivery=record_delivery(self.c,self.key,self.root,self.evidence)
        self.now+=86401
    def tearDown(self):
        self.c.close()
        self.tmp.cleanup()
    def clean(self,remote=True,worker=True,generation=1):
        return cleanup(self.c,self.key,generation,self.root,lambda _:remote,lambda _:worker)
    def test_24h_utc_and_idempotent(self):
        self.assertTrue(self.delivery['completed_at'].endswith('Z'))
        self.now=1001
        with self.assertRaises(Denied):self.clean()
        self.assertTrue(self.path.exists())
    def test_old_generation_never_deletes_new_iteration(self):
        self.c.begin_iteration(self.key)
        with self.assertRaises(Denied):self.clean()
        self.assertTrue(self.path.exists())
    def test_unsynced_changes_refuse(self):
        (self.path/'README.md').write_text('not uploaded')
        with self.assertRaisesRegex(Denied,'未上传'):self.clean()
    def test_missing_remote_asset_refuse(self):
        with self.assertRaisesRegex(Denied,'远端'):self.clean(remote=False)
        self.assertTrue(self.path.exists())
    def test_no_worker_termination_proof_refuse(self):
        with self.assertRaisesRegex(Denied,'终止'):self.clean(worker=False)
    def test_new_queued_update_refuse(self):
        self.c.enqueue('new',self.key,1,'update',SHA)
        with self.assertRaisesRegex(Denied,'新请求'):self.clean()
    def test_other_users_and_infrastructure_not_deleted(self):
        other=self.root/'other'
        other.mkdir()
        (other/'README.md').write_text('safe')
        record=dict(self.delivery,path=str(Path(self.tmp.name)))
        self.c.db.execute('UPDATE deliveries SET data=? WHERE project=?',(json.dumps(record),self.key))
        with self.assertRaises(Denied):self.clean()
        self.assertTrue((other/'README.md').exists())
        self.assertTrue(self.path.exists())
    def test_reparse_refuse_without_real_windows_link(self):
        original=Path.lstat
        def fake(path,*a,**kw):
            st=original(path,*a,**kw)
            if path==self.path:
                class Info:
                    st_mode=st.st_mode
                    st_file_attributes=0x400
                return Info()
            return st
        with patch.object(Path,'lstat',fake):
            with self.assertRaisesRegex(Denied,'reparse'):self.clean()
    def test_symlink_refuse_when_available(self):
        target=self.root/'outside'
        target.mkdir()
        try:(self.path/'link').symlink_to(target,target_is_directory=True)
        except OSError:self.skipTest('OS 未授予创建链接权限；reparse 拒绝另有模拟测试')
        with self.assertRaises(Denied):self.clean()
        self.assertTrue(target.exists())
    def test_wait_no_duplicate(self):
        bind_wait(self.c,self.key,1,'once1')
        bind_wait(self.c,self.key,1,'once1')
        with self.assertRaises(Denied):bind_wait(self.c,self.key,1,'once2')
    def test_os_specific_safe_outcome(self):
        with self.assertRaisesRegex(Denied,'adapter'):self.clean()
        self.assertTrue(self.path.exists())
        self.assertTrue((Path(self.tmp.name)/'control.sqlite').exists())
    def test_asset_must_be_download_verified(self):
        self.c.begin_iteration(self.key)
        # 缺少chat先失败，不能拿伪证据登记新交付。
        self.evidence['assets'][0]['downloaded_sha256']='0'*64
        with self.assertRaises(Denied):record_delivery(self.c,self.key,self.root,self.evidence)
