# 安全模型与边界

## 由代码判定的部分

- 仓库 immutable ID `1488552932` 与 owner ID 绑定；API 作者 numeric ID，不靠 login/正文签名授权。
- 静态路径规则拒绝穿越、绝对路径/UNC/盘符、反斜杠、控制/混淆字符、隐藏/保留目录、Windows 保留名/ADS/非法字符、尾点空格；git symlink/submodule 拒绝。
- 普通贡献者与 maintainer 修改客户项目均须 owner ID 或对应项目的 `code-contribution` 授权；源码目录固定原作者目录。仓库 owner 保留可信基础设施运营权限，不等于公众可自行声明 owner。
- 控制授权来自原作者真实 API 评论、单人 numeric ID、项目限定 scope；共建默认关闭、支持撤销、幂等防评论编辑重放。PR 自改 policy/registry 不能生效；静态 CI 使用可信 base 快照，合并前还需实时数据库授权复核。
- SQLite 事务、唯一项目租约、3槽/fencing/过期隔离和持久 generation；过期不自动释放。这里证明的是使用同一数据库的控制函数，不是限制具有任意 OS/Orca 权限的 agent。
- 固定 commit、单项目 tree/blob、Git hash、文件数/大小限制、无公众代码执行的可重复源码 ZIP、秘密路径过滤。秘密模式扫描不完整，必须最终 SHA 审核。
- 清理前 generation/路径/链接/reparse/未上传变更/远端资产/worker 证据检查；**安全删除 adapter 尚未实现，当前不删除**。

## CI 信任分离

默认 main 的 `pull_request_target` 工作流只能 checkout 可信 base 的 tools/tests/policy/registry/templates，PR head 仅 fetch 成 git 对象；绝不 checkout PR、使用 PR local action、安装 PR 依赖或执行 PR 测试。最小 `contents: read`，无写 token/secrets，checkout 不留凭据，Actions 固定不可变 commit SHA。工作流属于信任边界，外部 PR 即使自己宣称测试成功也不足以合并。

首次安装前 main 没有可信 validator，需要对已本地审核的同仓库 bootstrap push 运行候选基础设施测试，再审核全部 diff 与固定 SHA；旧 PR 的 bootstrap skip 不作验收。后续控制面候选代码同样要经可信审查后才能执行测试，不能仅凭 PR 作者账号放行。

## 当前未实现/未验证的执行边界

1. Docker daemon 未运行、WSL 停止，没有可验证无凭据/无宿主挂载/受限网络资源的沙箱。公众代码/生成客户代码/依赖/构建不在有 gh/Orca 凭据的本机执行；worktree/文件夹不是沙箱。旧可信模板的本机测试不授权公众运行。
2. Orca worker 启动和 GitHub 副作用没有强制最低权限代理。`guard` 不能阻止拿着主机账号/凭据的 agent 绕开入口；所有3项目实际运行硬上限、事件确定性执行仍待补。
3. `settle` 的 exact termination receipt、交付验收对象和 cleanup 回调是**可信 adapter 内部输入**，不能接受公众 JSON。真实 Orca 退出/子进程 adapter 尚未接入，不能拿 worker_done/TTL 当终止证明。
4. 独立聊天回执格式检查已写，启动仍依赖平台回执；worker-start 无强制 chat 标志，agent launch 的 chat 可能 fallback。不符合即停，不改全局设置。
5. 源码发布与平台运行分开。Release 目前策略禁用，草稿上传/下载/hash/幂等逻辑只经过模拟测试；可执行发布没有接口。没有真实客户版本不发空 Release。
6. Windows/POSIX 都没有已验证防 TOCTOU 的删除 adapter；清理检查通过也不删除。将来只清客户专属路径，保留授权/索引/Item，不保证系统备份/工具历史安全擦除。
7. 控制数据库所在目录需要可信账号独占 ACL 和备份；CLI 固定路径不等于 OS 权限隔离，数据库复制、多主机调度不受支持。API 返回和 git 元数据大小/完整树冲突进一步资源硬化仍需运营评估。

本次只读查询显示 Actions 默认 token 为 read、fork 首次贡献需审批，main 当前未设置 branch protection；因此不能声称 GitHub 已强制禁止所有越过检查的直接合并/推送。没有更改仓库权限配置。可信运营仍必须遵循最终 SHA 门禁。

不启用系统服务、全局配置、付费平台、外部部署、自托管 runner 或 Pages。所有者仅授权本仓库；不扩大至其他仓库。问题按 SECURITY.md 私下报告。
