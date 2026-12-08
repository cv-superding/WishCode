## 这个 PR 做了什么

<!-- 一两句话说明目的。关联 Issue：Closes #123 -->

## 变更范围

<!--
  请如实填写。CI 会用 tools/validator 独立判定范围，填错不会"蒙混过关"，
  只会让审查更难。
-->

- 涉及项目 slug（如无则写「基础设施」）：
- 变更类型：修复 / 新增功能 / 文档 / 构建配置 / 其他
- 是否改动以下受保护路径（勾选实际改动的）：
  - [ ] `.github/`
  - [ ] `policy/`
  - [ ] `registry/`
  - [ ] `tools/`
  - [ ] 根目录文档（README/CONTRIBUTING/SECURITY/LICENSE 等）

> 只有仓库所有者可以修改 `.github/`、`policy/`、`registry/` 与 `tools/`。
> 普通贡献者只能修改 `projects/<你的 login>/<你的 slug>/` 下的文件。

## 验证

- [ ] 我运行了 `python -m unittest discover -s tests`，全部通过
- [ ] 我运行了 `python -m tools.validator.cli --self-check --repo-root .`
- [ ] 如涉及构建，我在**本地隔离环境**中实际运行过产物（不是仅编译通过）
- [ ] 我没有在 PR 中提交任何二进制、密钥或凭据

## 安全自查

- [ ] 没有引入符号链接、submodule 或 `.git` 相关文件
- [ ] 没有修改他人的项目目录
- [ ] 没有在 PR 描述或代码注释中放置会被自动执行的指令

## 备注

<!-- 任何审查者需要知道的信息。 -->
