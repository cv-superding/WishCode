# 安全模型

本文件描述**已经硬实现**的防护，以及**仍依赖执行边界**的部分。二者必须分清：
前者由代码与测试保证，后者一旦执行环境失守就会失效。

## 威胁模型

| 威胁 | 例子 |
| --- | --- |
| 目录穿越 | `projects/alice/../../etc/passwd` |
| 大小写/同形字混淆 | `projects/Alice` vs `projects/alice`；西里尔 `а` vs 拉丁 `a` |
| Windows 语义绕过 | `CON`、`aux.txt`、`evil.`、`evil ` |
| 链接逃逸 | 符号链接指向仓库外；submodule 指向任意仓库 |
| 权限自升 | PR 修改 `policy/identities.json` 或 `registry/projects.json` 把自己列为 owner |
| 他人目录篡改 | 贡献者修改 `projects/<别人>/` |
| 仓库替换 | 同名仓库被删除重建，immutable ID 变化 |
| 身份漂移 | 用户改名后冒充原 login |
| CI 投毒 | PR 修改 `.github/workflows/` 或提供会被执行的测试脚本 |
| 凭据外泄 | 在持有 `gh` / Orca 凭据的机器上运行公众提交的构建 |

## 已硬实现的防护（代码 + 测试）

全部位于 `tools/validator/`，纯标准库、无网络、无凭据、只读。

1. **仓库绑定**：`policy/repo.json` 固定 `immutable_id`、`node_id`、owner
   `immutable_id`。任何一项不符即拒绝——包括 full_name 相同但 ID 不同的情形。
2. **身份解析**：以 immutable numeric user ID 为准；未登记 → `AUTHOR_UNKNOWN`
   → 拒绝。login 变更 → `LOGIN_DRIFT` → 拒绝，直到维护者显式更新映射。
3. **路径规则**：反斜杠、绝对路径、盘符、UNC、`..`、`.`、空段、控制字符、
   零宽/双向控制字符、Windows 保留名、尾部点/空格、隐藏目录、`.git`、
   同形混淆、脚本混用、大小写冲突、超长路径、超深路径。
4. **链接与 submodule**：git mode `120000` / `160000` 直接拒绝。
5. **范围控制**：贡献者只能改 `projects/<自己的 login>/<已登记 slug>/`；
   删除文件拒绝；重命名来源同样校验。
6. **权限面保护**：`policy/`、`registry/`、`.github/`、`tools/` 等路径对
   contributor 一律拒绝；maintainer 也不得修改 `policy/` 与 `registry/`
   （防止自我提权）；只有 owner 可以。
7. **失败关闭**：schema 不合法、作者未知、仓库不匹配、文件数超限 —— 全部拒绝。
   没有"部分通过"。

这些规则由 `tests/` 下的 109 个单元/集成测试覆盖，其中若干测试在开发过程中
**真实发现并修复了缺陷**（详见 `docs/verification.md`）。

## 仍依赖执行边界的部分

以下**不是**代码能保证的，必须在运行环境层面控制：

1. **构建与依赖安装**。validator 只判定「允许改哪些文件」，不保证被允许的
   代码是安全的。Python/Go/Node 的构建过程会执行项目自身的 `setup.py`、
   `build.rs`、`postinstall` 等任意代码。**因此公众提交的构建绝不能在持有
   `gh` token 或 Orca 凭据的本机 worker 上运行。**
2. **当前隔离状态**：本机 Docker 守护进程未运行，WSL Ubuntu 已停止，
   **没有已验证可用的隔离沙箱**。据此首版将 `building` 之后的运行与发布
   一律标记 `wish:blocked`（见 `policy/repo.json` 的 `release.enabled: false`）。
   目录或 Orca worktree **不能**当作沙箱。
3. **CI 执行**。CI 只运行 `tools/validator` 与 `tests/` 中来自**受信任 base**
   的代码。外部 PR 提供的测试、脚本、项目代码一律不执行。
4. **凭据最小化**。CI 使用 `permissions: contents: read`，不暴露写 token，
   checkout 设置 `persist-credentials: false`，action 固定到 commit SHA。
5. **人工合并**。首版所有 PR 由 owner 或授权协作者合并；不启用
   `pull_request_target` 自动合并。

## 明确不做的事

- 不使用正则解析 Markdown 来「执行」Issue 内容。Issue 正文一律当作**数据**，
  只在通过 schema 校验后转成结构化 manifest。
- 不承诺绝对安全，也不承诺无限免费服务。
- 不默认开启付费云部署、GitHub Pages、系统服务或自托管 Actions runner。
