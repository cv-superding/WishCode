# 许愿工单状态机

状态**只**存放在 GitHub Issue / Pull Request 的标签上。Bot 进程内存中不保存任何
运行状态——进程重启、机器更换、Orca 会话结束都不会丢失进度。

## 状态

| 标签 | 含义 | 谁可以设置 |
| --- | --- | --- |
| `wish:new` | 已收到，尚未检查 | 自动化（Issue 创建时） |
| `wish:triaged` | 身份、格式、范围初筛通过 | 自动化 |
| `wish:needs-info` | 缺信息，等待作者补充 | 自动化 / 维护者 |
| `wish:rejected` | 不符合规范或安全策略 | 自动化 / 维护者 |
| `wish:queued` | 已批准，等待构建槽位 | 自动化 |
| `wish:building` | 正在开发/构建 | 自动化（持锁后） |
| `wish:reviewing` | 产物待审查与测试 | 自动化 |
| `wish:delivered` | 已交付（PR 合并 / Release 完成） | 自动化 |
| `wish:blocked` | 被安全边界或外部条件阻塞 | 自动化 / 维护者 |

## 合法迁移

```
new ──► triaged ──► queued ──► building ──► reviewing ──► delivered
 │         │                     │             │
 │         ├──► needs-info ◄─────┘             └──► blocked
 │         │        │
 │         │        └──► triaged（补充信息后重新进入）
 │         └──► rejected
 └──► rejected / needs-info
```

允许的回退只有：`needs-info → triaged`、`building → blocked`、
`reviewing → blocked`、`blocked → queued`（条件恢复且人工确认后）。

**任何不在上表中的迁移都是错误**，自动化必须拒绝执行并留评论说明，
而不是"尽力尝试"。

## 幂等

每个工单在 GitHub 上有一个稳定的**幂等键**：

```
wishcode:<repository_immutable_id>:<issue_number>
```

规则：

1. 处理前先读取 Issue 当前标签。若已处于目标状态或更后状态，**直接返回**，
   不重复创建项目目录、不重复评论、不重复开 PR。
2. 同一幂等键同一时间只能有一个活跃运行。运行权通过
   `wish:building` 标签本身实现（标签是原子的），而不是本地锁文件。
3. 评论去重：自动化发布的每条评论以 HTML 注释标记幂等键，
   重复运行先扫描既有评论，命中则跳过。
4. 交付物以 commit SHA 绑定。若已存在针对同一 base SHA 的 PR，复用而不是新建。

## 限额与并发

| 项 | 首版取值 | 说明 |
| --- | --- | --- |
| 每用户同时 `queued`+`building` 工单 | 1 | 超出则保持 `triaged` 并说明 |
| 每用户 7 天内新建项目 | 3 | 防止刷仓库 |
| 全局同时 `building` | 1 | 保守；仅在有隔离环境后提高 |
| 单个工单构建尝试 | 2 | 失败后转 `blocked`，需人工 |
| 单个工单变更文件数 | 500 | 由 validator 硬限制 |

这些值写在 `policy/repo.json` 的 `limits` 字段中（首版见该文件），
调整需 owner 修改并过 CI。

## 恢复

自动化进程崩溃后，重启只需扫描 GitHub：

1. 列出带 `wish:building` 的 Issue —— 这些是「可能中断」的运行。
2. 检查是否存在对应分支/PR 与最新 SHA。
3. 有产物且通过验证 → 迁移到 `reviewing`；无产物 → 回退到 `queued`。
4. 全程不需要读取本地状态文件。

## 给协调者的受理 runbook

见 [docs/operations-runbook.md](operations-runbook.md)。
