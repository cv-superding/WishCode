# 状态、幂等与恢复

GitHub `wish:*` 标签只作用户可读投影，**不是锁，不提供原子 compare-and-swap**。可信运行状态存共享 SQLite 控制数据库和关联 Item，不存 bot memory；项目文件回收后授权/索引/交付元数据仍保留。数据库缺失、不可写或损坏时失败关闭，不能新建另一份继续取槽。

用户可见流程：new → triaged → queued → building → reviewing → delivered；缺信息 needs-info，不安全 rejected，隔离/权限/证据缺失 blocked。模板标签不会授予开发或合并权限。

控制面 job 状态：

- `queued`：身份和项目范围核实，绑定请求幂等键与 SHA。
- `active`：原子 claim 后持 worker ID、fence、deadline、auth_epoch。
- `quarantined`：TTL 过期或授权变化；禁止副作用，**仍占全局3槽与项目锁**。
- `revoked`：排队请求已无授权，不执行。
- `settled`：可信 supervisor 核实 exact worker/子进程终止后才释放槽。

`BEGIN IMMEDIATE` 串行化 claim，partial unique index 保证一个项目最多一项 active/quarantined。多进程测试覆盖8请求争3槽。同一 worker claim 重试复用原租约，不重复发槽。TTL 不是退出证明，过期后不自动回队；worker 结果不明或崩溃保持隔离，由可信 supervisor 恢复处理。每个副作用在事务内 guard，过期 fence 不可 heartbeat 复活。

Issue/comment/PR+SHA 是幂等键；同键参数不同拒绝，授权评论编辑不能替代新评论。同项目新迭代递增 generation，使旧清理 wait 失效；进行中复用原聊天，不能重复派发。交付、回收 wait ID 和 UTC 时间存持久记录。

3槽的库级原子性已测试，实际 Orca 启动与所有副作用尚未强制经网关，因此不宣称服务实际并发硬保证。每用户7日3项目/有限重试属于 policy 目标，当前尚未完整硬实现，不能把配置值当执行证据。跨机器/多控制数据库不支持，新增执行主机前必须设计统一服务，不复制数据库并行运行。

恢复时同时读数据库、Item、GitHub最新状态与 exact worker 运行信息；不能只扫描标签后释放旧槽。网络不明、live/unverifiable、未上传改动、远端资产缺失时保持 blocked。完整操作见 [Runbook](operations-runbook.md)。
