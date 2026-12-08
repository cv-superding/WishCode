# 验证记录

本文件记录首版在开发过程中**实际执行**的验证，以及测试发现的真实缺陷。
不记录"应该能工作"的东西。

## 环境

| 项 | 值 |
| --- | --- |
| 平台 | Windows 11 Home China 10.0.26300 |
| Python | 3.13.5 |
| Node | 24.13.0 |
| Go | 1.27.3 windows/amd64 |
| git | 2.53.0.windows.1 |
| Docker | 28.5.1（**守护进程未运行**） |
| WSL | Ubuntu（**已停止**） |

## 单元测试

```
python -m unittest discover -s tests
Ran 135 tests in ~2s
OK
```

覆盖范围：

| 测试文件 | 数量级 | 内容 |
| --- | --- | --- |
| `tests/test_pathcheck.py` | 40+ | 穿越、绝对路径、盘符、UNC、保留名、隐藏、同形字、大小写冲突、git mode |
| `tests/test_identity.py` | 30+ | 仓库绑定、身份解析、login 漂移、tamper 检查 |
| `tests/test_changecheck.py` | 35+ | 端到端范围判定、权限面、限额 |
| `tests/test_cli.py` | 8 | 退出码契约、fixtures 一致性 |
| `tests/test_make_payload.py` | 12 | `git diff --raw -z` 解析（含真实 git 仓库） |
| `tests/test_scaffold.py` | 15 | 骨架生成、路径防线、registry 写入 |

## 测试发现的真实缺陷（已修复）

开发过程中测试**确实失败过**，以下是修复记录。这不是"测试全绿所以没问题"，
而是"测试抓到了问题"。

| # | 缺陷 | 后果 | 修复 |
| --- | --- | --- | --- |
| 1 | `has_script_mixing` 把 CJK + ASCII 扩展名判为混淆 | `说明.md` 这类正常中文文件名被误拒 | 只在字母部分判定，并剥离扩展名 |
| 2 | `.gitignore`/`.gitattributes` 被当成 `.git` 保留区 | 项目无法拥有自己的忽略文件 | 加入显式允许列表 |
| 3 | `.github/` 被无条件判为致命路径 | 所有者自己也无法通过 CI 门禁 | 改由角色化受保护路径处理 |
| 4 | `valid_slug` 未检查长度 | 单字符 slug 通过校验 | 强制 2~40 字符 |
| 5 | 项目目录名用 `casefold()` 比较 | `projects/Alice` 可冒充 `projects/alice`（大小写不敏感文件系统上同一目录） | 改为逐字符精确比较 |
| 6 | maintainer 可修改 `registry/projects.json` | **可自我提权**：把自己登记为任意项目所有者 | maintainer 禁止修改 `policy/` 与 `registry/` 全部内容 |
| 7 | `git diff` 重命名解析路径顺序颠倒 | 把来源路径当成目标路径，范围判定错位 | 按 git 实际输出顺序（先来源后目标）修正 |
| 8 | 空路径字段未拒绝 | 截断的 diff 输入可能被静默接受 | 显式拒绝空路径 |
| 9 | `owner_id` 接受 `True` | Python 中 `bool` 是 `int` 子类，`True` 被当作 ID 1 | 显式排除 `bool` |
| 10 | Web 模板在模块顶层访问 `document` | Node 环境下测试直接崩溃 | 拆出纯函数，DOM 挂载改为可选 |
| 11 | Web 生产构建把 `*.test.js` 打进 `dist/` | 产物污染 | 构建脚本排除测试文件与 scripts 目录 |

## 构建模板实测

三套模板均在临时目录中实际生成并执行（**不是仅静态检查**）。

### Go

```
$ go test ./...
ok  .../internal/greeting  0.538s

$ go vet ./...
（无输出）

$ CGO_ENABLED=0 go build -trimpath -ldflags "-s -w" -o dist/e2e-go.exe ./cmd/app

$ ./dist/e2e-go.exe "Orca"
Hello, Orca!
```

产物大小 1,663,488 字节，SHA-256 `13EE96B6...DD4400CD`。

### Python

```
$ python -m pytest -q tests
1 passed

$ python src/main.py
Hello, WishCode!

$ python -m PyInstaller --onefile --name e2e-py ...
Build complete!

$ ./dist/e2e-py.exe
Hello, WishCode!
```

产物大小 8,036,279 字节。

### Web

```
$ npm test
ℹ tests 3
ℹ pass 3
ℹ fail 0

$ npm run build
built -> .../dist
```

`dist/` 内容仅 `index.html`、`src/main.js`、`src/style.css` —— 测试文件未被打包。

## CI

`.github/workflows/ci.yml` 包含三个 job：

| Job | 作用 | 是否执行 PR 代码 |
| --- | --- | --- |
| `trusted-tests` | 在 base 上跑验证器测试与 self-check | 否 |
| `change-scope` | 用 git 元数据判定变更范围 | 否（只读 git 对象） |
| `workflow-integrity` | 拒绝非所有者改动 `.github/` | 否 |

安全属性：

- 仅 `pull_request`，无 `pull_request_target`
- `permissions: contents: read`
- `persist-credentials: false`
- 所有 action 固定到 commit SHA
- PR head 只 `git fetch` 为对象，**从不 checkout**

## 构建隔离

**结论：没有已验证可用的隔离环境。**

- Docker CLI 存在但守护进程未运行（`dockerDesktopLinuxEngine` 管道不存在）
- WSL Ubuntu 状态为 `Stopped`

因此按策略将构建与发布标记为 `wish:blocked`，并且 `release.enabled = false`。
目录与 Orca worktree **不能**替代沙箱：它们与宿主共享文件系统与凭据。
