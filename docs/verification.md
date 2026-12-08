# 验证记录（2026-12-08 续接）

本记录区分实际验证、模拟验证、未实现和旧 worker 历史自述。允许安全预览基础设施合入，不代表整个服务可以全自动运营。

## 实际模型与工作区

- 本次 dispatch：`ctx_16dee548e35f`，session `9919c473-d25c-40d2-9703-d6fcafeee96e`。
- `worker-show --full` 的 requested/effective launch 均为 `claude`、`group/xingchi-gpt6[1m]`、`xhigh`；实际本会话 claude.exe argv 同样有 `--model=group/xingchi-gpt6[1m] --effort=xhigh`。
- 运行方式 `startOptions.mode.mode=structured`，`processIncarnation=structured:<上述session>`、effects sessionId 一致，证明本次是聊天，不把名字含 terminal 的内部资源字段误认为 CLI。
- worker 在父 folder workspace；实际现有 Git checkout 为 `F:/Code/Orca-Projects/Bots-WorkSpace/WishCode/WishCode`，未重复 clone/丢弃旧文件。
- Git workspace selector：`identity:wt2:local:cd94c539-1ebe-4b8b-99b9-831a235c4456`。
- 仓库 API 验证 immutable ID `1488552932`、owner ID `105969686`。

## 本机实际测试

Windows 11；仅运行本次已审查、自写可信基础设施的 Python 标准库测试，不安装依赖，不运行客户项目代码。

```text
python -I -X utf8 -c "import sys,unittest; sys.path.insert(0,r'F:/Code/Orca-Projects/Bots-WorkSpace/WishCode/WishCode'); suite=unittest.defaultTestLoader.discover(r'F:/Code/Orca-Projects/Bots-WorkSpace/WishCode/WishCode/tests'); r=unittest.TextTestRunner(verbosity=1).run(suite); sys.exit(not r.wasSuccessful())"
Ran 191 tests
OK (skipped=1)
```

1项跳过是 Windows 未获创建 symlink 权限；另有模拟 reparse 拒绝测试，不能将模拟说成已完成真实 Windows 链接删除验证。输出中的 malformed JSON/缺文件/缺参数 REJECT 是预期负向测试，不是隐藏的失败。

覆盖：

- 原有路径/身份/git raw diff/scaffold/CLI；本次修正 `000000` 删除 mode、Windows ADS/非法字符/设备上标别名、最终 SHA 必填、完整 head 树大小写目录碰撞、maintainer 重命名他人文件到 tools 的来源权限。
- API 作者与逐人授权：共建默认否、单人 scope、非原作者/自行授权/复制 grant 拒绝、撤销、改名固定目录、Issue/PR原始关联、编辑事件幂等拒绝。
- 共享调度：8个请求经4个独立进程争抢恰好3槽、同项目串行、幂等请求、崩溃重开不丢槽、旧租约/fence 拒绝、过期不释放、未证明退出拒绝 settle、数据库缺失/空文件/丢失控制表不得自动重建。
- 发布模拟：可重复 ZIP、过滤依赖/日志/秘密文件、README/build 自包含、下载 hash 不符不发布、部分上传恢复不重复资产、最终 SHA 错误/撤销租约拒绝、默认发布策略关闭。
- 恢复模拟：固定 commit，逐级 tree 仅请求目标项目 blob，验证 blob SHA/大小；不是整仓 ZIP 或全 clone。
- 回收门禁：旧 generation、不满24h、新 queued 请求、未上传改动、其他用户/基础设施路径、worker终止证明缺失、远端附件缺失、symlink/reparse 均拒绝。所有平台在前置检查后仍拒绝实际删除，因为没有已验证 OS adapter。
- README 五个完整 JSON 示例与三份 Issue 模板 JSON 均经同一解析器/schema 测试。

`git diff --check` 已实际通过。最终候选提交后再绑定 SHA 检查真实 `main...head` 全 diff 与完整树，CI 结论以相应 GitHub run 为准，不用旧 137 tests 或旧绿灯替代。

## 旧实现独立复核与修正

旧 `01fdbf0` 的4项 CI绿灯中，base validator 范围和base测试在空 main bootstrap 上跳过，不能算完整验收。原工作流还按作者放行 head checkout 测试，现已移除；改成默认 main 定义的 pull_request_target、仅可信 base 控制代码测试、候选 head 只 fetch git 对象，无 head checkout/PR脚本/依赖/本地 action。

首次 main 仅初始 README，需对本地全部审核过的 bootstrap 同仓库分支 push 运行候选测试，再检查固定最终 SHA；不能将“base尚无文件”当成功。工作流缺必需工具/测试时直接失败。Actions checkout/setup-python 均固定40位 commit，并已通过只读 GitHub API 确认这些提交存在；permissions=contents:read，persist-credentials=false。

旧 registry 按当前作者 login 回退会让改名/旧名重用混淆目录，现强制受信固定 directory；协作者始终写原作者目录。maintainer 不再天然拥有所有客户项目修改权。scaffold --force 原先会 rmtree，现完全禁用覆盖删除。标签原子锁的错误说法已移除。

## 平台与 GitHub 实际核查

- `Get-Service com.docker.service`：Stopped。
- `wsl --list --verbose`：Ubuntu/docker-desktop Stopped。
- 未开启服务，未修改全局配置，没有经过验证的客户构建沙箱。
- 两项已有自动化只读核查：`b5b95ac2-d5ca-434d-97ea-6ad507973241` 与 `53ec058d-0b3f-46a3-b7ba-2602f93ebe6b`，claude/指定路由/high；事件绑定 `github:188880189:1488552932`，未重复创建。
- Actions 默认权限 read；fork 审批策略 first_time_contributors；main branch protection 查询返回404 Branch not protected。没有修改这些设置，不能声称 GitHub 已硬强制所有门禁。
- 真实官方示例 Issue #2 已存在且打开，但没有在此基础设施聊天开发它，没有创建假项目/Release，也没有把所有者事件当外部用户事件验收。

## 仍未实现/未验证

1. 实际启动和副作用的强制代理、最低权限客户 worker、exact Orca/构建子进程终止 adapter，故不能宣称实际全局3项目硬上限。
2. 已有一次真实受监督客户chat/绑定（见下），不是所有公众事件、启动与副作用已被强制接入。worker-start仍受平台设置影响，未来每次须核实回执。
3. 真实 Release 上传/下载/tag/hash/重试闭环未跑；当前 release.enabled=false 强制拒绝上传，源码 ZIP 与平台构建阻塞分别说明。
4. Windows/POSIX防TOCTOU安全删除 adapter 未实现；24h时间/generation与拒删测试不等于24h自动清理已生效。没有实际已完成客户版本，因此没有创建一次性删除任务。
5. 每用户7日配额/完整重试策略、跨机器统一调度不完整；配置和runbook不能冒充硬控制。
6. 新客户不长期缓存全仓库历史；旧可信基础设施开发 checkout/Git历史保留，工具历史/备份不承诺安全擦除。

旧 worker 曾自述可信模板的本机 Go/Python/Web 构建通过，此处仅保留其历史属性，不作为本次独立运行证据，更不因此授权未来公众代码在主机执行。

## 受监督接线与新手入口续接（2026-12-08 至 2026-12-09）

- PR #1最终main为4f54f10ff89f8c62b3ab16ce355bdda11cebca0a，合并后CI 48091612024真实191测试全部通过/Linux无跳过；合并树与e560ac3候选一致。
- 新任务ctx_a897b8c61f21复用同一structured聊天，实际claude.exe argv仍为指定路由/xhigh。follow-up的reused_terminal字段表示输入发往原chat而没有新launch，不把null模型字段猜成新模型启动。
- 已首次显式建立唯一生产库及初始化尝试marker；专用控制/客户根局部ACL限当前账号/SYSTEM/Administrators，不是同账号完整权限agent的强隔离。未启动系统服务或改全局模型配置。
- 官方Issue #2 API作者105969686/User、Issue id6873474122、原始修订2026-12-08T14:39:39Z已读全文。原文SHA256为76a3478842b5e6f951fe3df790c76d5081a43fe2528cbfd84a2fc8c6ae301b5d；监督manifest保留原文及原Issue绑定，重查后才登记。共建关闭/grants空，没有赋权给任意协作者。
- 已实际enqueue/claim/guard/heartbeat：job1488552932:issue:2、项目105969686/snake-demo、generation1/fence1/auth_epoch1，启动幂等ID为wishcode-105969686-snake-demo-g1-launch-ctx_a897b8c61f21。客户目录是专属一级folder，未全仓clone。
- 协调者启动Item22 dispatch ctx_4edf6e894147，初始outcome_unknown不重复启动、不abandon、不释放槽；后取得exactWorker/live、structured、effective claude/指定路由/xhigh、正确workspace与session证据，并实际heartbeat及bind-chat成功。
- 本worker又直接通过tools.orca_receipt.fetch_receipt只读查询并成功规范化真实回执：session b640c1f5-9978-4892-8878-323233bc3650；生产库只读查询核实相同session/path/workspace/gen1。没有修改/释放该租约，也没有在基础设施聊天开发或启动demo。此为一次受监督有限静态阶段，不是运行成功、物理退出或无人值守3项目验收。
- 中文表单fixture经过parser -> schema -> API身份/原项目关联/授权 -> manifest，覆盖多段中文、未填可选项、恶意JSON/提示注入只作字符串、重复/未知字段、伪造作者、他人项目仅提议、旧JSON兼容及编辑重放拒绝。首页只需登录、填表、回原Issue看回复，进阶JSON移入docs/advanced-requests.md。未额外创建公开测试Issue。
- 当前本机可信测试210项通过，1项Windows真实symlink权限跳过；错误JSON/缺参数日志是预期负向测试。测试文档样例迁入docs后同步CI可信sparse清单包含docs，不执行客户代码。新增候选测试与合并后CI按最终SHA另核实，不能拿PR的base191测试冒充候选209测试。
- 源码Release仍默认关闭，未创建空Release或24hwait；安全删除仍未接入生产。后续Windows按句柄原型只能在独立测试临时目录验证，不得碰真实客户目录。
- 模型展示名gpt6.1sol和agent claude已加入首页页尾、项目README及Release说明模板；底层模型由路由决定、尚未独立确认，不抹除历史不同模型参与。
