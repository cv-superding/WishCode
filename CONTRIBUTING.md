# 贡献指南

普通用户直接用 [README](README.md) 的中文许愿/更新表单，不需要写代码或JSON。开发者的 new、update、code-contribution、collaboration 完整旧JSON及授权示例见 [进阶规范](docs/advanced-requests.md)。标题/标签/勾选声明不授权。

任何 GitHub 用户可提议；实施与合并需要原作者 numeric ID 或原作者真实 API 评论授予的项目 scope。共建默认否，开启不等于任何人有权。`update` 和 `code-contribution` 独立授权，可撤销；改名不改变所有权，代码仍在原作者固定目录。

## 直接 PR

- 先确认项目已受理登记，使用 PR 模板的完整 JSON，指明原作者 ID/project/原 Issue/change/acceptance。
- 只改登记的 `projects/<原作者固定目录>/<project>/`。协作者不另复制项目。
- 不改控制面（`.github/`、`policy/`、`registry/`、`tools/`、`tests/`、`templates/`、根文档）。维护者控制面修改走可信审核，不由公众 PR 自授权限。
- 不引入秘密、二进制、symlink/submodule、隐藏凭据文件、依赖/构建缓存。普通贡献者直接删除文件默认拒绝，需求在 Issue 说明。
- 本地自测应由贡献者在自己的安全环境进行，说明平台和固定 SHA；没有测就写未测。仓库 CI 不执行公众 PR 的测试、脚本、依赖或项目代码。

## 可信基础设施维护

只在已逐文件审查的可信代码副本运行：

```text
python -m tools.validator.cli --self-check --repo-root .
python -m unittest discover -s tests -v
```

默认 main 的可信 validator 判断范围，但绿灯不证明运行安全/实时协作权限。合并前必须读全 diff，复核最终 SHA 与实时授权；新 push 令旧证据失效。缺沙箱不运行公众构建，不假造 exe。

所有者已经授权 WishCode 质量达标后的自主合并，不需要让所有者逐项批准；不安全/未实现核心能力不得冒称上线。项目提交默认 MIT，提交者需有权公开；不要提交他人隐私。见 [安全模型](docs/security-model.md) 与 [运营规范](docs/operations-runbook.md)。
