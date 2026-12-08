# Checkpoint 2026-12-08

> 历史交接记录：以下是旧 worker 暂停时事实，不是当前能力声明。续接 worker 已核实指定路由/xhigh；最新状态请看 README、operations-runbook 与 verification。此文件保留旧记录，不据此重复暂停或沿用已过期测试/CI结论。

## 为什么停下

协调者转达所有者要求：所有 WishCode 开发/审查必须统一使用
`group/xingchi-gpt6[1m]`，effort 最低 high。

**本 worker 实际运行模型不是该路由**，因此按要求停止新的实现工作，
只做安全保存，不发布、不合并。

## 模型证据

```
$ orca agent models --agent claude
group/trae-deepseekv4.1flash[1m]   Trae-Deepseekv4.1flash · routing group (default)
group/xingchi-gpt6[1m]             group-xingchi-gpt6 · routing group
opus                               Trae-Deepseekv4.1flash · routing group (Opus)
sonnet                             Trae-Deepseekv4.1flash · routing group (Sonnet)
haiku                              Trae-Deepseekv4.1flash · routing group (Haiku)
```

- 目标模型 `group/xingchi-gpt6[1m]` 确实存在。
- 但本会话系统提示声明的模型是 `group/trae-deepseekv4.1flash[1m]`，
  即**默认路由**，不是目标路由。
- 本 worker 启动时未显式指定 `--model`，因此无法声称已切换。

结论：**模型不符**，不能继续以默认模型实现新功能。

## 当前进度

| 项 | 状态 |
| --- | --- |
| 分支 | `bootstrap/secure-wishcode-v1` |
| 本地 HEAD | `bf572d8fe6e6f3404d26500f732a8944f78cf1d0` |
| 远端 HEAD | `9e7e04dedabd5845af394a98786538a087750590` |
| PR | [#1](https://github.com/cv-superding/WishCode/pull/1)（OPEN，未合并） |
| 测试 | 137 tests OK |
| self-check | ACCEPT |
| CI | 4 个 job 全绿，但 `change-scope` 实为 bootstrap 跳过 |

### 本地领先远端一个提交

`bf572d8`「修复：文件数上限未从受信任 policy 读取」**已提交但未推送**。
该提交修复：`policy/repo.json` 的 `limits.max_files_per_change` 未被读取，
导致 payload 可自行提高上限绕过策略。已补 2 个测试。

### 已完成（已在 PR 中）

1. 仓库身份绑定（immutable ID `1488552932`、owner `105969686`）
2. 无凭据静态验证器：路径/身份/范围/链接/大小写/Unicode 混淆，137 测试
3. 三套构建模板，均实测可构建可运行（Go 1.66MB、PyInstaller 8.0MB、Web 静态）
4. CI：最小权限、action 固定 SHA、PR head 从不 checkout
5. Issue 表单（新建/更新/问题）、PR 模板、CODEOWNERS、labels
6. README/CONTRIBUTING/SECURITY/CODE_OF_CONDUCT/LICENSE
7. docs：安全模型、状态机、运营 runbook、验证记录

### 开发中测试发现的真实缺陷（11 项，已修复）

包括：maintainer 可自我提权、`projects/Alice` 大小写冒充、`.github` 被判死导致
所有者无法过门禁、重命名路径解析顺序颠倒、`bool` 被当作 ID、Web 模板在 Node
下崩溃、构建产物混入测试文件等。详见 `docs/verification.md`。

## 新增需求（尚未开始）

所有者追加 5 项，全部需要在新模型下实施：

1. **README 面向普通用户重写**：四种请求类型（new / update / code-contribution /
   collaboration）分离，可点击模板入口，完整示例。授权不靠标题或标签。
2. **多人共建**：Issue 增加「是否允许多人共建」默认否；开启后须由项目作者
   通过 API 可核实身份授权具体 numeric ID 与范围；提供申请/确认/撤销流程。
   源码仍保留原作者目录，不复制。
3. **Release ZIP**：每个完成验收的迭代上传 ZIP，tag/asset 含
   `owner-project-version`，附 SHA256，区分源码 ZIP 与平台可执行 ZIP，
   排除 `.git`/`.env`/凭据/依赖/缓存/日志；打包不跟随符号链接越界；
   不得伪称有 exe。
4. **全局并发上限 3 个项目**：超出排队，同项目串行；跨会话/重试使用共享
   持久化原子租约，处理过期锁、崩溃恢复、幂等；需补并发与授权/撤销测试。
5. 同步更新运营 prompt/runbook、安全 CI、README/模板/验证器；报告
   **实际已实现 vs 尚未完成**。

## 待办（续接时）

1. 先推送 `bf572d8`（已完成的修复）
2. 按新模型重做上述 5 项
3. 更新 `docs/verification.md` 与 README 的能力声明
4. 补齐并发/协作授权的测试后，再考虑合并 PR

## 未落实的限制（保持不变）

- **构建隔离不可用**：Docker 守护进程未运行、WSL 已停止。
  因此 `release.enabled = false`，构建与发布标记 `wish:blocked`。
  **ZIP Release 需求在隔离可用前无法安全实现**，只能先生成源码 ZIP。
- `change-scope` job 在本 PR 上是 bootstrap 跳过（base 无 `tools/`），
  合并后对后续 PR 才真正生效。不能把这次"通过"当作范围判定已验证。
- 端到端自动化由协调者配置，本 worker 未创建任何自动化。
