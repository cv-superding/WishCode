# 有限受监督运行：无客户代码 canary

本阶段仅实现控制文件并等实际监督 run；**实现、静态测试通过都不等于已验证运行沙箱**。原主机 Docker/WSL 不启动，不在本机执行生成项目/依赖/JS/构建。安全删除与源码 Release 仍独立未完成，不改 release.enabled。

## 平台、计费与来源

- 仓库 immutable ID 1488552932、owner ID 105969686、visibility public 已由 GitHub API 核实。
- [GitHub 计费文档](https://docs.github.com/en/billing/concepts/product-billing/github-actions)明确：公开仓库 standard GitHub-hosted runner 免费，large runner 仍计费。本 workflow 仅 `ubuntu-24.04` 标准 Linux，不启用 large/self-hosted、付费服务或新计费设置；不上传 artifact/cache，避开额外存储计费。本 canary 的机器可读结果留在 run 日志/summary。
- 官方 Playwright npm 1.65.2及 playwright-core 1.65.2版本与完整sha512锁在 `tools/runtime_canary/package-lock.json`，tarball URL明确为registry.npmjs.org；只在联网可信准备层 `npm ci --ignore-scripts --no-audit --no-fund`，不安装客户依赖/生命周期。
- MCR官方tag v1.65.2-noble的index digest为 `sha256:d25b33f3d4d72b7cdc149823ebe8ced8df5d9cd2ceb543cfc92e1bfac071d2e5`，Linux/amd64 manifest为 `sha256:3f936b2fe433744e8e63bb238a2659b9eb1fdd201d7aa65e4c43f2a84726f97c`，构建固定后者。MCR manifest/config及npm registry元数据已直接核实，记录见 image.json，不猜可变tag。
- [官方Docker指南](https://playwright.dev/docs/docker)说明浏览器镜像不自带Playwright npm驱动，root会禁用Chromium sandbox；推荐不可信网页使用非root并额外允许部分namespace syscall。**本任务不增加seccomp权限、SYS_ADMIN、privileged或关闭sandbox**，默认Docker seccomp不支持时如实blocked。

## 信任边界

`.github/workflows/runtime-canary.yml` 仅 main 手动 workflow_dispatch，输入严格 `wc-canary-<32hex>` 唯一ID和完整40hex candidate_sha；run-name显示唯一ID。运行时只checkout github.sha 的可信canary目录，不取客户内容，candidate_sha只是证据绑定而非执行输入，不把当前base冒充客户输出SHA。只读contents、无OIDC/显式secrets、checkout不保留凭据；表达式不直接拼进shell脚本。

宿主只执行审核过的 run.py 和Docker准备，可信构建上下文仅Dockerfile/package.json/完整lock/canary.mjs四文件；不包括客户目录、Git、凭据、HOME。联网只在官方镜像/受信锁依赖准备阶段。

执行容器network none、read-only、pwuser非root、cap-drop ALL、no-new-privileges、默认seccomp、private IPC；内存1GiB且禁止额外swap、2CPU、128 PID、1024 fd、禁止core dump、128MiB shm、256MiB tmpfs。没有宿主路径/docker.sock绑定或host env透传；entrypoint env -i只留下非秘密常量。容器日志64KiB×1，可信运行90秒硬超时，联网pull/build共享9分钟总上限，单次管理命令15秒，job15分钟上限；预留终止和清理时间，平台级强制取消仍不能由应用保证清理成功。核对 `docker create` 返回的完整容器ID及实际名称/镜像后才启动；超时/失败确认该ID不再Running再移除，清除失败不标passed。若create超时且未取得ID，则记录 `creation_outcome_unknown` 并blocked，不凭同名对象猜测接管；临时runner由平台回收，不自动重试该请求。

canary先检查实际inspect配置及容器内UID、CapEff=0、NoNewPrivs=1、Seccomp=2、只读根实际写入拒绝、tmpfs可写、网络仅loopback与外连拒绝、实际cgroup内存/CPU/PID上限、无凭据环境/宿主路径。stdin常量→tmpfs文件→stdout结果验证最小数据生命周期，不凭文字假定只读root加docker cp可以工作。

宿主同时核对实际tmpfs/shm/ulimit和完整entrypoint；缺失任何必需检查项均不采纳passed。基础约束全部通过才用chromiumSandbox=true启动受信空白页面，读取chrome://sandbox实际Namespace/Seccomp-BPF状态，然后受信按钮交互/截图hash；不设置no-sandbox、不放宽默认seccomp。不能启动就是blocked，且没有客户代码被执行。输出严格有界单行JSON，宿主只按数据记录；此有界可信收集方式**尚不接受任意客户输出**。

## 监督触发与恢复

必须先可信审查并合main、main CI及策略允许后才由监督者触发。每次生成新唯一validation_id并持久化到控制记录；禁止在结果未知时重复dispatch。用gh workflow run的exact run链接；若CLI未返回URL，用唯一ID和完整时间窗分页查run-name，仅唯一匹配可采纳，不取latest。没有收到链接不是“没运行”，先查明状态。

此任务的PR#3 CI因GitHub公开仓库默认event policy阻止pull_request_target而startup_failure（run48102455655，jobs=[]），不是测试失败。需管理员决定仅ci.yml的repo级event allowlist；未获授权不改设置、不绕过合并。canary虽用workflow_dispatch不依赖该事件，安装到main仍遵真实门禁。协调者统一处理策略/持久wait；worker不创建重复自动化，不用sleep/watch脚本冒充监督。

## 成功后才能做的下一步

本canary不加载客户项目。通过后才考虑在同等受限容器中测试固定SHA的snake-demo。协调者已确认静态写入结束，并已授权接手12文件的受信冻结；冻结与备份可独立进行，但所有操作仍须实时guard、显式heartbeat及读前读后身份/清单核查。仅作纯数据安全读取、独立静态审查/hash、Git Data唯一候选/PR及远端tree复核。不得运行客户package.py/JS于宿主，不重新enqueue偷换旧job base SHA。独立受信逻辑/浏览器驱动和有界客户输出通道尚需单独审核实现，源码Release/物理退出/24h回收也不会因canary通过自动完成。
