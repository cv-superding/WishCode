# 可信工具入口

所有工具仅从已经审核的基础设施副本导入/执行，公众项目 checkout 不进入 Python 导入路径；公众 JSON 不能冒充受信 API 回执。工具不是 OS 沙箱或凭据隔离层。

## 静态 validator

`python -m tools.validator.cli --self-check --repo-root .`

`python -m tools.validator.cli --input change.json --repo-root . --json`

退出码0 ACCEPT / 1 REJECT / 2 输入/用法错误。输入含 schema_version=1、repository.id/owner.id、base.branch/完整sha、head.完整sha、API author.id/login、files 数组。文件含 path、status、git mode，重命名含 previous_path。CI 使用 `tools/ci/make_payload.py` 从 git 原始 NUL 分隔元数据生成，不由 PR 自报可信路径。payload 只能降低不能提高受信 policy 文件数上限。

owner 可维护控制面；maintainer 不能改 policy/registry，客户项目仍需原作者或项目 code-contribution 授权。未知身份/路径、非法类型、跨项目、链接、Windows危险路径拒绝。完整树碰撞与内容安全还需最终 SHA 检查，不能只看变更文件名。静态 registry 快照不代替实时撤销检查。

## 共享控制与请求

- `tools.forms`：中文新建/更新表单Markdown -> schema；API作者生成归属与wish-Issue编号，原项目链接经登记/API核实；不执行描述中的代码或提示。
- `tools.requests`：严格JSON、旧表单“请求 JSON”兼容、四类request schema；不从标题/标签推断授权。
- `tools.gateway` / `tools.operate`：固定生产库及隔离导入路径的绝对CLI；ingest/ingest-pr直接GitHub API核实actor，enqueue/claim/guard/heartbeat/bind-chat/status/export-registry；变更命令须显式--supervised，无监督默认拒绝，flag不等于OS隔离。已存在生产库不重复init。
- `tools.orca_receipt`：直接查询固定Orca worker-show，规范化exact/live/structured/effective模型和session证据，事务内guard绑定；不证明物理退出。具体调用见 [Runbook](../docs/operations-runbook.md)。
- `tools.control.Control`：BEGIN IMMEDIATE、3全局槽、同项目串行、持久幂等/fencing、授权范围与撤销、chat/generation。过期租约占槽直到可信 exact worker termination adapter 确证退出。不要把公众 JSON 直接传 settle/bind_chat。

控制数据库首次初始化由可信运营者执行，不放项目目录/仓库内；不是自动创建第二份数据库。不同机器/多控制数据库并行不支持。实际 worker 启动代理尚未接入，不能据库测试宣称服务实际3项目硬上限。

## 单项目 I/O / 发布 / 回收

- `tools.project_io.fetch_project`：固定 commit、目标项目树和 blob，验证哈希/路径/mode/大小，不 clone 整仓。
- `source_zip`：纯数据可重复 ZIP，自含 README/build，过滤常见秘密文件/依赖/日志并扫描明显秘密；不执行构建，不代表完整秘密检测。
- `tools.release.publish_source`：最终 SHA 源码验收/秘密审核 + 租约 guard + 草稿/幂等资产/实际下载校验后发布；策略默认关闭，真实网络流程未验收，只有模拟测试。不支持 executable。
- `tools.lifecycle`：记录UTC24h交付/generation/wait ID、回收前证据检查。安全删除 adapter 未实现，所有平台在门禁后仍拒删；没有实际项目不建空回收任务。

## scaffold

`python tools/scaffold.py --login <API-login> --slug <project> --platform web --owner-id <numeric-id> --repo-root <专属客户目录>`

离线复制受信模板，不执行模板；只向全新目录写，不覆盖/不删除，--force 已禁用。--register 仅可信运营可用，输出不是实时授权来源；公众 PR 不能自改 registry。

## 测试

`python -m unittest discover -s tests -v`，仅 Python 标准库。测试使用临时目录、模拟网络和真实临时 git 元数据，不执行客户项目代码。运行测试的可信性取决于测试文件已审查；不能在 fork checkout 中执行其自带 tests。
