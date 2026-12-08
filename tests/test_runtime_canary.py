"""仅测试可信canary配置/输入合同，不在本机调用Docker或运行浏览器。"""
from contextlib import redirect_stdout
import io
import json
from pathlib import Path
import subprocess
import unittest
from unittest.mock import patch

from tools.runtime_canary.run import ENTRYPOINT, REQUIRED_CHECKS, inspect_policy, main

ROOT = Path(__file__).resolve().parents[1]
CANARY = ROOT / 'tools/runtime_canary'


def config():
    return dict(Mounts=[], Config=dict(User='pwuser',
                Env=['PATH=/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin', 'LANG=C.UTF-8', 'LC_ALL=C.UTF-8', 'PLAYWRIGHT_BROWSERS_PATH=/ms-playwright'],
                Entrypoint=list(ENTRYPOINT), Cmd=[]), HostConfig=dict(
                    NetworkMode='none', ReadonlyRootfs=True, Privileged=False,
                    CapDrop=['ALL'], CapAdd=None, SecurityOpt=['no-new-privileges=true'],
                    IpcMode='private', Memory=1073741824, MemorySwap=1073741824,
                    NanoCpus=2000000000, PidsLimit=128, ShmSize=134217728,
                    Tmpfs={'/tmp': 'rw,nosuid,nodev,size=268435456,mode=1777'},
                    Ulimits=[dict(Name='nofile', Hard=1024, Soft=1024), dict(Name='core', Hard=0, Soft=0)],
                    LogConfig=dict(Type='local', Config={'max-size': '64k', 'max-file': '1'})))


class TestRuntimeCanary(unittest.TestCase):
    def test_secure_config_contract(self):
        self.assertTrue(all(inspect_policy(config()).values()))
        for field, value in [('NetworkMode', 'host'), ('ReadonlyRootfs', False),
                             ('CapAdd', ['SYS_ADMIN']), ('SecurityOpt', ['seccomp=unconfined']),
                             ('Memory', 0), ('PidsLimit', 0)]:
            data = config()
            data['HostConfig'][field] = value
            self.assertFalse(all(inspect_policy(data).values()), field)
        data = config()
        data['Mounts'] = [dict(Type='bind', Source='/home/runner', Destination='/host')]
        self.assertFalse(inspect_policy(data)['no_user_host_mounts'])
        data = config()
        data['Config']['Env'].append('GITHUB_TOKEN=do-not-pass')
        self.assertFalse(inspect_policy(data)['no_host_env'])

    def test_only_bounded_tmpfs_is_accepted(self):
        data = config()
        data['Mounts'] = [dict(Type='tmpfs', Source='', Destination='/tmp')]
        self.assertTrue(all(inspect_policy(data).values()))
        for mount in [dict(Type='tmpfs', Source='/host', Destination='/tmp'),
                      dict(Type='volume', Source='/var/lib/docker/volumes/x', Destination='/tmp'),
                      dict(Type='tmpfs', Source='', Destination='/opt')]:
            data['Mounts'] = [mount]
            self.assertFalse(inspect_policy(data)['no_user_host_mounts'])
        for field, value in [('Tmpfs', {'/tmp': 'rw,size=0'}), ('ShmSize', 0),
                             ('Ulimits', []), ('Binds', ['/host:/tmp']), ('VolumesFrom', ['other'])]:
            data = config()
            data['HostConfig'][field] = value
            self.assertFalse(all(inspect_policy(data).values()), field)
        for field, value in [('Entrypoint', ['/usr/bin/env', '-i', 'sh']), ('Cmd', ['sh'])]:
            data = config()
            data['Config'][field] = value
            self.assertFalse(inspect_policy(data)['entrypoint_clears_environment'])

    def test_inputs_fail_before_docker(self):
        for sha, vid in [('main', 'wc-canary-' + 'a'*32), ('a'*40, 'bad;input'), ('A'*40, 'wc-canary-' + 'a'*32)]:
            with patch('tools.runtime_canary.run.command') as docker, self.assertRaises(SystemExit):
                main(['--validation-id', vid, '--candidate-sha', sha])
            docker.assert_not_called()

    def test_runner_contract_fails_before_docker(self):
        valid = dict(GITHUB_ACTIONS='true', GITHUB_REPOSITORY_ID='1488552932',
                     GITHUB_REF='refs/heads/main', GITHUB_SHA='d'*40, RUNNER_ENVIRONMENT='github-hosted')
        for key, value in [('GITHUB_REPOSITORY_ID', '1'), ('GITHUB_REF', 'refs/heads/other'),
                           ('RUNNER_ENVIRONMENT', 'self-hosted'), ('GITHUB_SHA', 'main')]:
            env = dict(valid, **{key: value})
            with patch('tools.runtime_canary.run.sys.platform', 'linux'), \
                 patch.dict('os.environ', env, clear=True), \
                 patch('tools.runtime_canary.run.command') as docker, self.assertRaises(SystemExit):
                main(['--validation-id', 'wc-canary-' + 'a'*32, '--candidate-sha', 'e'*40])
            docker.assert_not_called()

    def simulate(self, *, mode='passed'):
        vid, cid, image = 'wc-canary-' + 'a'*32, 'c'*64, 'sha256:' + 'b'*64
        calls, running, removed = [], False, False
        result = dict(schema_version=1, kind='no-customer-code-canary', status='passed',
                      checks={name: dict(ok=True, detail=None) for name in REQUIRED_CHECKS}, blocked=[])
        if mode == 'missing_checks':
            result['checks'] = {}
        if mode == 'wrong_result_shape':
            result = []

        def docker(args, **kwargs):
            nonlocal running, removed
            calls.append(args)
            if args[0] == 'ps':
                return cid.encode() if mode == 'existing' else b''
            if args[0] == 'build':
                self.assertEqual({p.name for p in Path(args[-1]).iterdir()},
                                 {'Dockerfile', 'package.json', 'package-lock.json', 'canary.mjs'})
                return image.encode()
            if args[0] == 'create':
                if mode == 'create_unknown':
                    raise subprocess.TimeoutExpired('docker create', 60)
                return cid.encode()
            if args[0] == 'inspect':
                self.assertEqual(args[1], cid)
                data = config()
                if mode == 'bad_config':
                    data['HostConfig']['NetworkMode'] = 'host'
                data.update(Id=cid, Name='/' + vid, Image=image,
                            State=dict(Running=running, ExitCode=0, OOMKilled=False, Error=''))
                return json.dumps([data]).encode()
            if args[0] == 'kill':
                self.assertEqual(args[1], cid)
                running = False
            if args[0] == 'rm':
                self.assertEqual(args[1], cid)
                self.assertFalse(running)
                if mode == 'cleanup_failure':
                    raise RuntimeError('remove failed')
                removed = True
            return b''

        def attach(args, **kwargs):
            nonlocal running
            self.assertEqual(args, ['docker', 'start', '-a', '-i', cid])
            self.assertEqual(kwargs['input'], b'{"canary":"trusted-only"}\n')
            if mode == 'timeout':
                running = True
                raise subprocess.TimeoutExpired(args, 90)
            return subprocess.CompletedProcess(args, 0, json.dumps(result).encode(), b'')

        env = dict(GITHUB_ACTIONS='true', GITHUB_REPOSITORY_ID='1488552932',
                   GITHUB_REF='refs/heads/main', GITHUB_SHA='d'*40, RUNNER_ENVIRONMENT='github-hosted')
        output = io.StringIO()
        with patch('tools.runtime_canary.run.sys.platform', 'linux'), \
             patch.dict('os.environ', env, clear=True), \
             patch('tools.runtime_canary.run.command', side_effect=docker), \
             patch('tools.runtime_canary.run.subprocess.run', side_effect=attach) as start, \
             redirect_stdout(output):
            rc = main(['--validation-id', vid, '--candidate-sha', 'e'*40])
        return rc, json.loads(output.getvalue()), calls, removed, start.call_count

    def test_simulated_success_and_exact_id_cleanup(self):
        rc, evidence, calls, removed, starts = self.simulate()
        self.assertEqual(rc, 0)
        self.assertEqual(evidence['status'], 'passed')
        self.assertTrue(evidence['container_removed'] and removed)
        self.assertEqual(starts, 1)
        self.assertNotIn('kill', [c[0] for c in calls])

    def test_simulated_timeout_kills_then_removes(self):
        rc, evidence, calls, removed, _ = self.simulate(mode='timeout')
        self.assertEqual(rc, 1)
        self.assertEqual(evidence['status'], 'blocked')
        self.assertTrue(removed and evidence['container_removed'])
        verbs = [c[0] for c in calls]
        self.assertLess(verbs.index('kill'), verbs.index('rm'))

    def test_simulated_fail_closed_cases(self):
        for mode in ['bad_config', 'cleanup_failure', 'missing_checks', 'wrong_result_shape',
                     'create_unknown', 'existing']:
            with self.subTest(mode=mode):
                rc, evidence, calls, removed, starts = self.simulate(mode=mode)
                self.assertEqual(rc, 1)
                self.assertEqual(evidence['status'], 'blocked')
                if mode in {'bad_config', 'create_unknown', 'existing'}:
                    self.assertEqual(starts, 0)
                if mode in {'create_unknown', 'existing'}:
                    self.assertFalse(removed)
                    self.assertFalse(any(c[0] in {'kill', 'rm'} for c in calls))
                if mode == 'create_unknown':
                    self.assertTrue(evidence['creation_outcome_unknown'])

    def test_version_image_and_complete_lock(self):
        image = json.loads((CANARY / 'image.json').read_text(encoding='utf-8'))
        package = json.loads((CANARY / 'package.json').read_text(encoding='utf-8'))
        lock = json.loads((CANARY / 'package-lock.json').read_text(encoding='utf-8'))
        version = image['playwright_version']
        self.assertEqual(package['dependencies'], {'playwright': version})
        self.assertEqual(set(lock['packages']), {'', 'node_modules/playwright', 'node_modules/playwright-core'})
        for name in ['playwright', 'playwright-core']:
            data = lock['packages']['node_modules/' + name]
            self.assertEqual(data['version'], version)
            self.assertEqual(data['resolved'], f'https://registry.npmjs.org/{name}/-/{name}-{version}.tgz')
            self.assertTrue(data['integrity'].startswith('sha512-'))
        dockerfile = (CANARY / 'Dockerfile').read_text(encoding='utf-8')
        self.assertIn('FROM mcr.microsoft.com/playwright@' + image['linux_amd64_digest'], dockerfile)
        self.assertIn('npm ci --ignore-scripts', dockerfile)
        self.assertIn('USER pwuser', dockerfile)
        driver = (CANARY / 'canary.mjs').read_text(encoding='utf-8')
        self.assertIn('chromiumSandbox: true', driver)
        self.assertNotIn("args: ['--no-sandbox']", driver)

    def test_workflow_main_read_only_and_static_context(self):
        text = (ROOT / '.github/workflows/runtime-canary.yml').read_text(encoding='utf-8')
        self.assertIn('runs-on: ubuntu-24.04', text)
        self.assertIn('persist-credentials: false', text)
        self.assertIn("github.ref == 'refs/heads/main'", text)
        self.assertIn('contents: read', text)
        self.assertNotIn('secrets.', text)
        self.assertNotIn('id-token:', text)
        self.assertNotIn('pull_request_target:', text)
        self.assertEqual(text.count('${{ inputs.'), 3)
