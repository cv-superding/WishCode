"""GitHub 临时 Linux runner 的可信宿主控制，仅无客户代码 canary。"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import time

ROOT = Path(__file__).resolve().parent
IMAGE = 'mcr.microsoft.com/playwright@sha256:3f936b2fe433744e8e63bb238a2659b9eb1fdd201d7aa65e4c43f2a84726f97c'
FILES = {'Dockerfile', 'package.json', 'package-lock.json', 'canary.mjs'}
ENTRYPOINT = ['/usr/bin/env', '-i', 'PATH=/usr/local/bin:/usr/bin:/bin', 'HOME=/tmp',
              'LANG=C.UTF-8', 'PLAYWRIGHT_BROWSERS_PATH=/ms-playwright',
              'node', '/opt/wishcode-canary/canary.mjs']
REQUIRED_CHECKS = {
    'non_root', 'no_new_privileges', 'seccomp_filter', 'capabilities_dropped',
    'environment_allowlist', 'no_host_paths', 'readonly_root_actual', 'tmp_is_tmpfs',
    'tmpfs_writable', 'only_loopback', 'external_network_denied', 'memory_limit_actual',
    'pids_limit_actual', 'cpu_limit_actual', 'bounded_trusted_input', 'driver_version',
    'chromium_sandbox_requested', 'browser_sandbox_actual', 'trusted_browser_interaction',
    'trusted_screenshot',
}


def command(args, *, timeout=15, data=None):
    p = subprocess.run(['docker', *args], input=data, capture_output=True, timeout=timeout, check=False)
    if len(p.stdout) > 65536 or len(p.stderr) > 65536:
        raise RuntimeError('Docker 输出超过64KiB限制')
    if p.returncode:
        raise RuntimeError(f'Docker {args[0]} 失败: ' + p.stderr.decode('utf-8', 'replace')[:2000])
    return p.stdout


def inspect_policy(info):
    h, c = info['HostConfig'], info['Config']
    return {
        'network_none': h['NetworkMode'] == 'none',
        'readonly': h['ReadonlyRootfs'] is True,
        'no_user_host_mounts': all(m.get('Type') == 'tmpfs'
                                   and m.get('Destination') == '/tmp'
                                   and not m.get('Source') for m in info['Mounts'])
                              and not h.get('Binds') and not h.get('VolumesFrom'),
        'bounded_tmpfs': h.get('Tmpfs') == {'/tmp': 'rw,nosuid,nodev,size=268435456,mode=1777'}
                         and h.get('ShmSize') == 134217728,
        'bounded_ulimits': sorted(h.get('Ulimits') or [], key=lambda v: v['Name']) == [
            {'Name': 'core', 'Hard': 0, 'Soft': 0},
            {'Name': 'nofile', 'Hard': 1024, 'Soft': 1024}],
        'non_root': c['User'] == 'pwuser',
        'no_privileged': h['Privileged'] is False,
        'all_caps_dropped': h.get('CapDrop') == ['ALL'] and not h.get('CapAdd'),
        'no_new_privileges': h.get('SecurityOpt') == ['no-new-privileges=true'],
        'private_ipc': h['IpcMode'] == 'private',
        'resource_limits': h['Memory'] == 1073741824 and h['MemorySwap'] == 1073741824 and h['NanoCpus'] == 2000000000 and h['PidsLimit'] == 128,
        'bounded_log': h['LogConfig']['Type'] == 'local' and h['LogConfig']['Config'] == {'max-size': '64k', 'max-file': '1'},
        'no_host_env': c['Env'] == ['PATH=/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin', 'LANG=C.UTF-8', 'LC_ALL=C.UTF-8', 'PLAYWRIGHT_BROWSERS_PATH=/ms-playwright'],
        'entrypoint_clears_environment': c['Entrypoint'] == ENTRYPOINT and not c.get('Cmd'),
        'no_custom_seccomp': h.get('SecurityOpt') == ['no-new-privileges=true'],
    }


def main(argv=None):
    parser = argparse.ArgumentParser()
    parser.add_argument('--validation-id', required=True)
    parser.add_argument('--candidate-sha', required=True)
    args = parser.parse_args(argv)
    if not re.fullmatch(r'wc-canary-[0-9a-f]{32}', args.validation_id) or not re.fullmatch(r'[0-9a-f]{40}', args.candidate_sha):
        raise SystemExit('验证ID或固定SHA非法')
    if (sys.platform != 'linux' or os.environ.get('GITHUB_ACTIONS') != 'true'
            or os.environ.get('RUNNER_ENVIRONMENT') != 'github-hosted'
            or os.environ.get('GITHUB_REPOSITORY_ID') != '1488552932'
            or os.environ.get('GITHUB_REF') != 'refs/heads/main'
            or not re.fullmatch(r'[0-9a-f]{40}', os.environ.get('GITHUB_SHA', ''))):
        raise SystemExit('只允许本仓库main的GitHub-hosted临时Linux runner')
    name = args.validation_id
    evidence = {'schema_version': 1, 'validation_id': name, 'input_sha': args.candidate_sha,
                'control_sha': os.environ.get('GITHUB_SHA'), 'kind': 'no-customer-code-canary',
                'image': IMAGE, 'project': '105969686/snake-demo',
                'status': 'blocked', 'container_removed': False}
    container_id = None
    preparation_deadline = time.monotonic() + 540

    def preparation_timeout():
        remaining = preparation_deadline - time.monotonic()
        if remaining <= 0:
            raise RuntimeError('可信准备阶段超过9分钟总上限')
        return remaining

    try:
        if command(['ps', '-aq', '--filter', f'name=^/{name}$']).strip():
            raise RuntimeError('同验证ID已有容器，拒绝重复运行/清理他人容器')
        command(['pull', IMAGE], timeout=preparation_timeout())
        # 全新仅受信四文件构建上下文；不把repo或客户目录传给Docker。
        with tempfile.TemporaryDirectory(prefix='wishcode-trusted-canary-') as tmp:
            context = Path(tmp)
            hashes = {}
            for filename in sorted(FILES):
                source = ROOT / filename
                if source.is_symlink() or not source.is_file() or source.stat().st_size > 65536:
                    raise RuntimeError('受信构建文件形状非法')
                data = source.read_bytes()
                hashes[filename] = hashlib.sha256(data).hexdigest()
                (context / filename).write_bytes(data)
            evidence['trusted_files_sha256'] = hashes
            image = command(['build', '--pull=false', '--network=default', '-q', str(context)], timeout=preparation_timeout()).decode().strip()
            if not re.fullmatch(r'sha256:[0-9a-f]{64}', image):
                raise RuntimeError('构建未返回唯一镜像ID')
        evidence['prepared_image_id'] = image
        evidence['create_attempted'] = True
        created_id = command(['create', '--name', name, '-i', '--network=none', '--read-only', '--user=pwuser',
                 '--cap-drop=ALL', '--security-opt=no-new-privileges=true', '--ipc=private',
                 '--memory=1g', '--memory-swap=1g', '--cpus=2', '--pids-limit=128',
                 '--shm-size=128m', '--tmpfs=/tmp:rw,nosuid,nodev,size=268435456,mode=1777',
                 '--ulimit=nofile=1024:1024', '--ulimit=core=0:0',
                 '--log-driver=local', '--log-opt=max-size=64k', '--log-opt=max-file=1', image]).decode().strip()
        if not re.fullmatch(r'[0-9a-f]{64}', created_id):
            raise RuntimeError('创建未返回唯一容器ID；禁止按名称接管未知对象')
        container_id = created_id
        evidence['container_id'] = container_id
        info = json.loads(command(['inspect', container_id]))[0]
        if info['Id'] != container_id or info['Name'] != '/' + name or info['Image'] != image:
            raise RuntimeError('容器ID、名称或镜像与本次创建不符')
        checks = inspect_policy(info)
        evidence['host_checks'] = checks
        if not all(checks.values()):
            raise RuntimeError('容器实际配置不符；不启动: ' + ','.join(k for k, v in checks.items() if not v))
        # 此阶段仅可信有界脚本，stdin为常量。客户执行不得复用此未审查的输出收集接口。
        run = subprocess.run(['docker', 'start', '-a', '-i', container_id], input=b'{"canary":"trusted-only"}\n',
                             stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=90, check=False)
        evidence['attach_exit_code'] = run.returncode
        if len(run.stdout) > 16384 or len(run.stderr) > 65536:
            raise RuntimeError('运行输出超过上限')
        state = json.loads(command(['inspect', container_id]))[0]['State']
        evidence['container_state'] = {k: state[k] for k in ['Running', 'ExitCode', 'OOMKilled', 'Error']}
        if state['Running']:
            raise RuntimeError('未确证容器退出')
        result = json.loads(run.stdout)
        if (not isinstance(result, dict) or result.get('kind') != 'no-customer-code-canary'
                or type(result.get('schema_version')) is not int or result['schema_version'] != 1):
            raise RuntimeError('canary结果形状不支持')
        evidence['result'] = result
        actual_checks = result.get('checks', {})
        checks_passed = (isinstance(actual_checks, dict)
                         and REQUIRED_CHECKS <= actual_checks.keys()
                         and all(isinstance(v, dict) and v.get('ok') is True
                                 for v in actual_checks.values()))
        if (run.returncode == 0 and state['ExitCode'] == 0 and state['OOMKilled'] is False
                and result.get('status') == 'passed' and result.get('blocked') == []
                and checks_passed):
            evidence['status'] = 'passed'
    except (OSError, ValueError, KeyError, RuntimeError, subprocess.TimeoutExpired) as exc:
        evidence['error'] = str(exc)[:4000]
    finally:
        if container_id:
            try:
                state = json.loads(command(['inspect', container_id]))[0]['State']
                if state['Running']:
                    command(['kill', container_id])
                state = json.loads(command(['inspect', container_id]))[0]['State']
                if state['Running']:
                    raise RuntimeError('容器仍在运行，禁止标清除')
                command(['rm', container_id])
                evidence['container_removed'] = not command(['ps', '-aq', '--filter', f'id={container_id}']).strip()
            except (OSError, ValueError, KeyError, RuntimeError, subprocess.TimeoutExpired) as exc:
                evidence['cleanup_error'] = str(exc)[:2000]
                evidence['status'] = 'blocked'
    if evidence.get('create_attempted') and not container_id:
        evidence['creation_outcome_unknown'] = True
    if not evidence['container_removed']:
        evidence['status'] = 'blocked'
    output = json.dumps(evidence, ensure_ascii=False, indent=2)
    # 仅可信canary结果；不把任意客户输出交给GITHUB_STEP_SUMMARY或workflow命令解析。
    print(output)
    summary = os.environ.get('GITHUB_STEP_SUMMARY')
    if summary:
        with open(summary, 'a', encoding='utf-8') as f:
            f.write('## 无客户代码 canary\n\n```json\n' + output + '\n```\n')
    return 0 if evidence['status'] == 'passed' else 1


if __name__ == '__main__':
    raise SystemExit(main())
