# WishCode

面向 GitHub 用户的开源许愿开发工坊：描述需求 → 受理与排队 → 项目代码 → 审核 → 独立版本 ZIP。

> **当前是安全基础设施预览版，不是已经上线的全自动软件工厂。**
> 可以提交需求、更新提议、协作申请和代码 PR。身份/范围验证、共享队列、源码打包与回收前置检查有实现和测试；事件到受监督聊天的确定性启动、实际运行项目数硬限制、平台隔离构建和本机安全删除尚未完成。
> **没有已验证沙箱时，不在持有 GitHub/Orca 凭据的主机执行公众代码、依赖或构建，不生成或宣称 exe。**

[新建许愿](https://github.com/cv-superding/WishCode/issues/new?template=new-wish.yml) · [申请更新](https://github.com/cv-superding/WishCode/issues/new?template=update-request.yml) · [申请协作](https://github.com/cv-superding/WishCode/issues/new?template=collaboration.yml) · [提交 PR](https://github.com/cv-superding/WishCode/compare) · [Releases](https://github.com/cv-superding/WishCode/releases)

## 先准备两项信息

1. GitHub 登录账号。打开 `https://api.github.com/users/你的用户名`，查看整数 `id`（不是 `node_id`）。用户名只作展示，**numeric ID 决定归属**。
2. 项目标识 `project`：小写字母、数字与连字符，2～40 字符，不含连续 `--`，例如 `focus-timer`。项目身份是 `owner_id/project`，不同用户可以使用相同 slug。

下列示例使用仓库所有者真实 ID `105969686`；**你必须替换为自己的 ID**。示例 `focus-timer` 和关联 Issue `123` 只是演示值，不是已交付项目。原作者目录在受理时固定为 `projects/<当时的 login>/<project>/`；改名后仍属于原 numeric ID，不自动搬迁目录。协作者也写在此目录，不复制到自己名下。

## 1. 新建项目（new）

打开 [新建许愿表单](https://github.com/cv-superding/WishCode/issues/new?template=new-wish.yml)，选择是否多人共建，默认**否**。即使选择“是”，也不自动授权任何人。

将下列完整 JSON 复制进“请求 JSON”，不用加 Markdown 代码围栏。`issue: 0` 表示这条尚未获得编号的新 Issue。`template` 选择 `python` / `go` / `web`，分别对应 Python、Go、零依赖前端模板；模板不保证任何平台都能单文件运行。

```json
{
  "schema_version": 1,
  "type": "new",
  "owner_id": 105969686,
  "project": "focus-timer",
  "issue": 0,
  "template": "web",
  "collaboration_enabled": false,
  "features": ["设置1～60分钟", "开始、暂停、重置", "离线使用"],
  "change": "新建零依赖专注计时器，不需要登录或云同步",
  "acceptance": ["打开项目页面能设置分钟", "暂停后数字保持不变", "倒计时到0显示结束提示"]
}
```

表单的“是否允许多人共建”选择为实际开关，解析器覆盖 JSON 同名字段，避免两种答案不一致。提交后等待受理；标签只是展示状态，不是授权或锁。需求不足会询问，安全边界不满足会说明 `blocked`，不保证实现时间或必定实现。

真实官方示例：[snake-demo 贪吃蛇许愿 #2](https://github.com/cv-superding/WishCode/issues/2)。这是所有者授权创建的真实需求，**本基础设施版本尚未交付它的项目或 Release**，因此这里不放假下载链接；所有者自己创建的事件也不等于外部用户事件已验证。

## 2. 迭代已有项目（update）

打开 [更新申请](https://github.com/cv-superding/WishCode/issues/new?template=update-request.yml)。填写**原作者**的 ID、原项目 slug 和原始许愿 Issue 编号，不是新更新 Issue 的编号。也可以在原 Issue 发表相同 JSON 评论。

```json
{
  "schema_version": 1,
  "type": "update",
  "owner_id": 105969686,
  "project": "focus-timer",
  "issue": 123,
  "change": "新增键盘空格暂停/继续，不改变原有按钮行为",
  "acceptance": ["空格能暂停和继续", "输入分钟数时空格不会误触发", "重置仍能恢复设置值"]
}
```

任何人可以提议，但只有原作者或取得该项目 `update` 授权的人才可实施。未授权不会自动开发、合并或发布。更新只从固定 commit SHA 取回目标项目及必要目录元数据，不先全仓库 clone/整仓 ZIP；取回不等于允许运行。

## 3. 自己贡献代码（code-contribution）

1. 找到项目在可信登记表中的固定目录。尚未登记的新项目先开 new Issue。
2. 在自己的 fork 中只修改这个项目，提交 PR；不要动 `.github/`、`tools/`、`tests/`、`policy/`、`registry/` 或他人目录。需要删除文件先在 Issue 说明，普通贡献者的直接删除默认拒绝。
3. 在 PR 模板“请求 JSON”中填写完整数据：

```json
{
  "schema_version": 1,
  "type": "code-contribution",
  "owner_id": 105969686,
  "project": "focus-timer",
  "issue": 123,
  "change": "修复暂停后重置显示错误",
  "acceptance": ["暂停后点击重置恢复初始分钟", "重复重置不会创建多个计时器"]
}
```

需要原作者身份或明确的 `code-contribution` 授权。只有 `update` 授权不能直接合并代码。PR 作者以 GitHub API 为准，正文的“我是作者”、标签、标题或粘贴的授权文本都不能赋权。CI 只读取公众 PR 的 git 元数据，不运行它提供的脚本、测试、依赖或工作流；范围检查通过不代表代码运行安全。详见 [贡献指南](CONTRIBUTING.md)。

## 4. 多人共建：申请、授权、撤销（collaboration）

申请者打开 [协作表单](https://github.com/cv-superding/WishCode/issues/new?template=collaboration.yml)，`collaborator_id` 填自己的真实 numeric ID，`owner_id/project/issue` 指向原项目。下面的 `12345678` 是演示占位 ID，需替换。

```json
{
  "schema_version": 1,
  "type": "collaboration",
  "owner_id": 105969686,
  "project": "focus-timer",
  "issue": 123,
  "action": "request",
  "collaborator_id": 12345678,
  "scopes": ["update", "code-contribution"],
  "change": "申请维护计时器，只限该项目",
  "acceptance": ["仅获得 focus-timer 的更新与代码贡献范围"]
}
```

**原作者**在该协作 Issue 或原项目 Issue 发表一条完整新评论，明确逐人确认：

```json
{
  "schema_version": 1,
  "type": "collaboration",
  "owner_id": 105969686,
  "project": "focus-timer",
  "issue": 123,
  "action": "grant",
  "collaborator_id": 12345678,
  "scopes": ["update", "code-contribution"],
  "change": "我授权此 numeric ID 在此项目内协作",
  "acceptance": ["不涉及基础设施或其他项目"]
}
```

- 原作者必须先开启多人共建。最初为“否”时，先以相同完整评论把 `action` 改为 `enable`；随后另发 `grant`。`enable` 本身不授权任何人。
- 撤销：原作者复制完整授权 JSON，**另发新评论**，把 `action` 改为 `revoke`，`scopes` 列要撤销的范围。`disable` 关闭整个项目共建并清空逐人授权。
- 不编辑旧授权评论来改变权限：同一评论 ID 的不同正文会被拒绝，须新评论留下可审计记录。
- 真实 API `comment.user.id` 必须等于原作者 ID，拒绝自行授权、代签和复制文本冒充。授权记录在可信共享控制数据库，公众 PR 不能修改。
- 撤销后旧运行能力失效并进入隔离，占槽保留到 supervisor 确证进程退出；不靠 TTL 假设 worker 已停止。平台评论进入网关的端到端延迟仍未验证，不承诺即时处理。

## 5. 下载项目版本与校验

在 [本仓库 Releases](https://github.com/cv-superding/WishCode/releases) 选择目标版本，核对说明中的 owner numeric ID、项目、版本与完整 commit SHA。

- tag：`<owner-id>-<project>-<x.y.z>`。
- 源码 ZIP：`<owner-id>-<project>-<x.y.z>-source.zip`，自含项目 README 和独立构建入口，不需要整仓库；**源码验收不冒充运行验收**。
- 平台可执行 ZIP 应另外注明平台与运行验证证据；当前没有已验证构建沙箱，因此不生成/不承诺可执行包。
- 选择上述独立项目 asset，不要把 GitHub 自动生成的整仓库 `Source code (zip)` 当作独立项目包。
- 下载 `SHA256SUMS.txt`，用 `Get-FileHash 文件.zip -Algorithm SHA256`（PowerShell）或 `sha256sum 文件.zip`（Linux）核对。

源码打包不执行项目，过滤依赖、缓存、日志及常见秘密文件，拒绝 symlink/submodule/越界路径，并需最终 SHA 的人工或可信安全审核；模式扫描不能发现所有秘密。首次没有已验收客户版本时不发空 Release。发布实现有模拟后端测试，真实 Release 上传/下载链路尚未验收，默认策略关闭。

## 本机保留、独立聊天与排队

目标是每个客户项目独立 Claude 支线聊天与专属临时目录，进行中的同项目复用原聊天。模型必须是 `group/xingchi-gpt6[1m]`，effort 至少 `high`；启动回执不是 chat 则停止，不能把 terminal 冒充聊天。

源码确认远端提交、Release ZIP 可下载且 SHA256 一致、验收通过、worker 确证退出后，记录 UTC 完成时间和24小时到期时间、固定 SHA、资产 ID、路径、workspace、cleanup generation。协调者为真实交付建立一次性 Orca 回收 wait，每日巡检补漏；新迭代令旧 generation 失效并取消旧 wait。

**实际限制：回收门禁已实现，但本机 Windows 尚无经验证防 reparse/TOCTOU 的删除 adapter，当前拒绝自动删除，不能承诺已实现24h清理。** 不删 GitHub、共享控制元数据、可信基础设施 checkout 或聊天历史。未来回收也不是安全擦除，不保证抹除工具历史、系统备份和 Git 历史；新的客户路径不建立长期整仓 bare cache。现有基础设施开发 checkout 保留，不突然删除活动 workspace。

全局目标最多3项目同时推进、同项目串行、超出排队。SQLite `BEGIN IMMEDIATE`、唯一项目占用、fencing 与过期隔离有多进程测试。**这证明通过该数据库的槽位原子性，不证明所有 Orca 启动均被强制代理；实际3项目硬上限仍未端到端验证。**

## 当前能力与不具备的能力

| 链路 | 当前证据与边界 |
| --- | --- |
| 路径、仓库 ID、身份与项目范围 | 静态 validator + 单元/集成测试；只读，不证明源码安全 |
| 逐人协作与撤销 | API 身份入口 + 共享数据库 + 幂等/撤销测试；公众不能改控制记录 |
| 全局3槽与同项目串行 | 多进程数据库测试；实际 worker 启动/副作用代理尚未强制接通 |
| 固定 SHA 单项目恢复 | tree/blob API 实现 + 模拟测试，不获取其他项目 blob |
| 源码 ZIP / Release | 可重复 ZIP 与草稿/校验流程；真实发布未验收、策略默认关闭 |
| 平台构建/运行 | **blocked**：Docker 服务未运行、WSL 停止；未自行开启服务 |
| 24h回收 | generation/路径/未上传改动/worker/远端证据检查；安全删除 adapter **blocked** |
| 自动化 | 已有事件与每日规则，无重复创建；事件到执行网关的强制接入未验证 |

可信基础设施测试仅使用 Python 标准库：`python -m unittest discover -s tests -v`；策略自检：`python -m tools.validator.cli --self-check --repo-root .`。只在已审查可信基础设施副本运行，不在公众 checkout 中运行或把其 tests 当可信测试。

[运营 Runbook](docs/operations-runbook.md) · [安全边界](docs/security-model.md) · [状态机](docs/state-machine.md) · [验证记录](docs/verification.md)

自动化需要本机在线、Orca 可用和可信编排侧凭据；关机/离线时无法准时受理或回收。不承诺绝对安全、无限免费，不默认部署云服务、Pages、自托管 runner 或开启付费服务。

## 公开与许可

基础设施和新项目默认 [MIT](LICENSE)。提交者需有权公开代码，不得提交密钥、密码、令牌或他人隐私。安全问题请按 [SECURITY.md](SECURITY.md) 私下报告。另见 [行为准则](CODE_OF_CONDUCT.md)。
