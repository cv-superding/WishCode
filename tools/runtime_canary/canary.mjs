// 仅受信 canary，不加载任何客户文件。结果为单行有界 JSON，不打印任意日志。
import fs from 'node:fs';
import os from 'node:os';
import net from 'node:net';
import crypto from 'node:crypto';
import { chromium } from 'playwright';

const result = { schema_version: 1, kind: 'no-customer-code-canary', checks: {}, blocked: [] };
const check = (name, ok, detail = null) => {
  result.checks[name] = { ok: ok === true, detail };
  if (!ok) result.blocked.push(name);
};
const status = fs.readFileSync('/proc/self/status', 'utf8');
const statusValue = name => status.match(new RegExp(`^${name}:\\s*(.+)$`, 'm'))?.[1];
let server;
try {
  check('non_root', process.getuid() !== 0, process.getuid());
  check('no_new_privileges', statusValue('NoNewPrivs') === '1');
  check('seccomp_filter', statusValue('Seccomp') === '2');
  check('capabilities_dropped', /^0+$/.test(statusValue('CapEff') ?? ''));
  const allowedEnv = ['HOME', 'LANG', 'PATH', 'PLAYWRIGHT_BROWSERS_PATH'];
  check('environment_allowlist', Object.keys(process.env).every(k => allowedEnv.includes(k)), Object.keys(process.env).sort());
  check('no_host_paths', ['/var/run/docker.sock', '/github/workspace', '/github/home', '/home/runner'].every(p => !fs.existsSync(p)));
  let rootReadonly = false;
  try { fs.writeFileSync('/ms-playwright/wishcode-root-probe', 'must-not-write', { flag: 'wx' }); }
  catch (e) { rootReadonly = e.code === 'EROFS'; }
  check('readonly_root_actual', rootReadonly);
  const mounts = fs.readFileSync('/proc/self/mountinfo', 'utf8');
  check('tmp_is_tmpfs', mounts.split('\n').some(line => line.includes(' /tmp ') && line.includes(' - tmpfs ')));
  fs.writeFileSync('/tmp/canary-data.json', JSON.stringify({ trusted: true }), { flag: 'wx' });
  check('tmpfs_writable', JSON.parse(fs.readFileSync('/tmp/canary-data.json', 'utf8')).trusted === true);
  const interfaces = Object.keys(os.networkInterfaces());
  check('only_loopback', interfaces.every(name => name === 'lo'), interfaces);
  const networkDenied = await new Promise(resolve => {
    const socket = net.createConnection({ host: '1.1.1.1', port: 443 });
    socket.setTimeout(1500);
    socket.once('connect', () => { socket.destroy(); resolve(false); });
    socket.once('error', e => { socket.destroy(); resolve(['ENETUNREACH', 'EHOSTUNREACH', 'EPERM', 'EACCES'].includes(e.code)); });
    socket.once('timeout', () => { socket.destroy(); resolve(false); });
  });
  check('external_network_denied', networkDenied);
  const cgroup = name => fs.readFileSync(`/sys/fs/cgroup/${name}`, 'utf8').trim();
  check('memory_limit_actual', BigInt(cgroup('memory.max')) <= 1073741824n, cgroup('memory.max'));
  check('pids_limit_actual', Number(cgroup('pids.max')) <= 128, cgroup('pids.max'));
  const cpu = cgroup('cpu.max').split(' ').map(Number);
  check('cpu_limit_actual', cpu.length === 2 && cpu[0] > 0 && cpu[0] / cpu[1] <= 2, cgroup('cpu.max'));
  // 先证实 stdin -> tmpfs -> stdout 数据生命周期，不依赖只读容器 stopped docker cp 的未验证行为。
  const input = fs.readFileSync(0, 'utf8');
  fs.writeFileSync('/tmp/canary-input.json', input, { flag: 'wx' });
  check('bounded_trusted_input', input === '{"canary":"trusted-only"}\n'
    && fs.readFileSync('/tmp/canary-input.json', 'utf8') === input);
  check('driver_version', JSON.parse(fs.readFileSync('/opt/wishcode-canary/node_modules/playwright/package.json', 'utf8')).version === '1.65.2');
  if (result.blocked.length) throw new Error('基础容器约束未全部通过，不启动浏览器');
  server = await chromium.launchServer({ headless: true, chromiumSandbox: true, timeout: 20000 });
  const args = server.process().spawnargs;
  check('chromium_sandbox_requested', !args.includes('--no-sandbox') && !args.includes('--disable-setuid-sandbox'));
  const browser = await chromium.connect(server.wsEndpoint());
  const diagnostics = await browser.newPage();
  await diagnostics.goto('chrome://sandbox', { timeout: 10000 });
  const sandbox = await diagnostics.locator('body').innerText();
  check('browser_sandbox_actual', /Namespace Sandbox\s+Yes/i.test(sandbox) && /Seccomp-BPF sandbox\s+Yes/i.test(sandbox), sandbox.slice(0, 3000));
  await diagnostics.close();
  const page = await browser.newPage();
  await page.setContent('<!doctype html><meta charset="utf-8"><button id="b">受信按钮</button><output id="n">0</output><script>document.querySelector("#b").onclick=()=>document.querySelector("#n").textContent="1"</script>');
  await page.locator('#b').click();
  check('trusted_browser_interaction', await page.locator('#n').textContent() === '1');
  const png = await page.screenshot();
  check('trusted_screenshot', png.length > 8 && png.length < 131072 && png.subarray(0, 8).equals(Buffer.from([137,80,78,71,13,10,26,10])), { bytes: png.length, sha256: crypto.createHash('sha256').update(png).digest('hex') });
  await browser.close();
} catch (e) {
  check('execution_completed', false, String(e.message).slice(0, 4000));
} finally {
  if (server) await server.close().catch(() => {});
}
result.status = result.blocked.length ? 'blocked' : 'passed';
const output = JSON.stringify(result);
if (Buffer.byteLength(output) > 16384) throw new Error('结果超过输出上限');
process.stdout.write(output + '\n');
process.exitCode = result.blocked.length ? 1 : 0;
