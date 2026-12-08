# WishCode

面向所有 GitHub 用户的**开源许愿开发工坊**：提交一个 Issue 说清楚你想要什么，
自动化会受理、检查、开发，并把结果以公开代码的形式交付。

> **先说清楚边界**：这不是「无限免费的软件代工」，也不承诺绝对安全。
> 当前首版**尚未打通端到端自动交付**，具体能力见 [当前实际能力](#当前实际能力与限制)。

---

## 它想解决什么

想写个小工具，但懒得搭脚手架、配构建、写 README？把需求写成 Issue 就行。

每个许愿对应仓库里的一个独立目录：

```
projects/<你的 login>/<项目 slug>/
```

按用户与项目隔离，互不干扰。代码全部公开，构建入口同时提供 Windows 与 Linux/macOS。

## 怎么用

### 许愿

1. 打开 [新建许愿](https://github.com/cv-superding/WishCode/issues/new?template=new-wish.yml)
2. 填写项目 slug、目标平台、功能需求、验收条件
3. 等待受理。状态会以 `wish:*` 标签体现在 Issue 上

已有项目想加功能，用 [更新已有项目](https://github.com/cv-superding/WishCode/issues/new?template=update-request.yml)。

### 自己提交代码

只能改 `projects/<你的 login>/<你的 slug>/` 下的文件。详见 [CONTRIBUTING.md](CONTRIBUTING.md)。

### 本地验证

```bash
git clone https://github.com/cv-superding/WishCode.git
cd WishCode

# 校验策略文件自身一致性
python -m tools.validator.cli --self-check --repo-root .

# 运行全部测试（纯标准库，无第三方依赖）
python -m unittest discover -s tests
```

## 处理流程

```
Issue 提交
   │
   ▼
 wish:new ──► wish:triaged ──► wish:queued ──► wish:building
                  │                              │
                  ├──► wish:needs-info            ▼
                  └──► wish:rejected        wish:reviewing
                                                 │
                                                 ▼
                                            wish:delivered
                                    （或 wish:blocked）
```

状态**只**存在 GitHub Issue 标签上，不在 Bot 内存里。进程重启后扫描标签即可恢复。

完整规则见 [docs/state-machine.md](docs/state-machine.md)。

## 目录结构

```
.
├── .github/              # Issue 表单、PR 模板、CI
│   ├── ISSUE_TEMPLATE/
│   ├── workflows/ci.yml
│   └── PULL_REQUEST_TEMPLATE.md
├── policy/               # 安全策略（受保护，仅所有者可改）
│   ├── repo.json         # 仓库 immutable ID 绑定
│   └── identities.json   # user ID -> login/role 映射
├── registry/
│   └── projects.json     # 已受理项目登记表
├── tools/
│   ├── validator/        # 无凭据静态安全验证器（核心）
│   ├── ci/               # CI 辅助：把 git diff 转成验证器输入
│   └── scaffold.py       # 项目骨架生成器
├── templates/            # 构建模板：python / go / web
├── projects/             # 各用户的项目（按 login/slug 隔离）
├── tests/                # 验证器与脚手架的单元测试
└── docs/                 # 安全模型、状态机、运营 runbook
```

## 安全设计

核心思路：**公众输入一律是数据，身份与范围由代码判定，而不是靠提示词**。

| 防护 | 实现方式 |
| --- | --- |
| 仓库身份 | 绑定 immutable numeric ID `1488552932`，同名仓库不认 |
| 用户身份 | 以 GitHub user ID 为准，改名不改变所有权 |
| 路径穿越 | 拒绝 `..`、绝对路径、盘符、UNC、反斜杠 |
| Windows 语义 | 拒绝 `CON`/`aux.txt`/尾部点空格等保留形式 |
| Unicode 混淆 | 检测同形字与零宽/双向控制字符 |
| 链接逃逸 | 拒绝符号链接（mode 120000）与 submodule（160000） |
| 权限自升 | `policy/`、`registry/` 仅所有者可改 |
| 失败关闭 | 未知身份、schema 错误、仓库不匹配 → 一律拒绝 |

详细说明与**哪些防护仍依赖执行边界**见 [docs/security-model.md](docs/security-model.md)。

> **重要**：验证器只判定「允许改哪些文件」，不判定「代码是否安全」。
> 构建过程会执行项目自身的任意代码，因此公众提交**不能**在有凭据的机器上构建。

## 当前实际能力与限制

这一节请务必读完。

### 已经可用

- ✅ 静态安全验证器：纯标准库、离线、只读，135 个单元测试覆盖
- ✅ 仓库身份绑定（immutable ID + owner ID）
- ✅ 身份解析与权限判定（owner / maintainer / contributor 三级）
- ✅ 路径、链接、大小写、Unicode 混淆等风险检测
- ✅ 三套构建模板，均已在本机实测通过：
  - Python：`pytest` 通过，PyInstaller 单文件 exe 实测可运行（约 8 MB）
  - Go：`go test`/`go vet` 通过，CGO 关闭编译出 1.66 MB 单文件 exe 实测可运行
  - Web：`node --test` 通过，生产构建产出纯静态文件
- ✅ CI：最小权限、action 固定 commit SHA、不执行 PR 代码

### 尚不可用 / 有限制

- ❌ **端到端自动交付未打通**。Issue → 代码 → PR 的自动化流水线由协调者另行配置，
  本仓库只提供规范、验证器与模板。
- ❌ **没有已验证的构建隔离**。本机 Docker 守护进程未运行、WSL 已停止，
  因此公众代码的构建与发布一律标记 `wish:blocked`。
  目录或 worktree **不是**沙箱。
- ❌ **Release 默认关闭**（`policy/repo.json` 中 `release.enabled: false`）。
- ⚠️ 构建产物不是"单文件无依赖"的通用承诺：
  - PyInstaller 产物**平台相关**，Windows exe 必须在 Windows 上实测
  - Go 的 `CGO_ENABLED=0` 仅在无 cgo 依赖时才接近静态
  - Web 项目产出静态文件，不是桌面程序
- ⚠️ 未经验证的产物不会发布。发布时须按项目名命名并附 SHA-256 校验和。
- ⚠️ 不承诺无限免费服务，也不默认开启付费云部署、GitHub Pages 或自托管 runner。

### 运行前提

自动化运行时需要：

- **这台电脑在线**，且 Orca 运行时可用
- 一个具备 `repo` 权限的 GitHub 凭据（仅在受信任的编排侧使用，不下发给公众代码）

电脑关机、断网或 Orca 停止时，许愿不会被处理。

## 许可

本仓库代码采用 [MIT 许可](LICENSE)。

**请注意**：提交到本仓库的所有代码都会公开。不要在 Issue、PR 或项目代码中放入
任何密钥、令牌、密码或他人隐私数据。参见 [SECURITY.md](SECURITY.md)。

## 参与

- 贡献指南：[CONTRIBUTING.md](CONTRIBUTING.md)
- 行为准则：[CODE_OF_CONDUCT.md](CODE_OF_CONDUCT.md)
- 安全问题请私下报告，不要开公开 Issue。
