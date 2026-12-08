# 贡献指南

感谢你愿意参与。请先读完本文再提交，能省掉很多来回。

## 两种参与方式

### 1. 许愿（开 Issue）

使用 [新建许愿](https://github.com/cv-superding/WishCode/issues/new?template=new-wish.yml)
表单。请把「功能需求」和「验收条件」写清楚——越具体越容易被受理。

对已交付项目提修改，用 [更新已有项目](https://github.com/cv-superding/WishCode/issues/new?template=update-request.yml)。

### 2. 直接提交代码（开 PR）

**你只能修改自己名下的项目目录：**

```
projects/<你的 GitHub login>/<项目 slug>/
```

不能修改：

- `projects/<别人的 login>/` 下的任何内容
- `.github/`、`policy/`、`registry/`、`tools/` 与根目录文档
- 不能删除文件（如需删除请在 Issue 中说明）

如果你的项目尚未被受理创建，请先开 Issue，不要直接建目录。

## 本地检查

提交前请运行：

```bash
python -m unittest discover -s tests
python -m tools.validator.cli --self-check --repo-root .
```

想预览 CI 对你的 PR 的判定，可以生成同样的输入再跑一次：

```bash
python tools/ci/make_payload.py \
  --base-sha origin/main \
  --head-sha HEAD \
  --author-id <你的 user id> \
  --author-login <你的 login> \
  --repo-id 1488552932 \
  --owner-id 105969686 \
  --out /tmp/change.json

python -m tools.validator.cli --input /tmp/change.json --repo-root .
```

## 代码规范

- Python：标准库优先，格式化用 `black`（行宽 100），不使用未声明依赖。
- Go：`gofmt` + `go vet` 必须通过。
- Web：不引入构建期依赖，纯静态文件即可。
- 提交信息用中文或英文均可，但请说明**为什么**改，而不只是改了什么。

## 绝对不要做的事

- 不要提交任何形式的密钥、令牌、密码、私钥。
- 不要引入符号链接、submodule、`.git` 相关文件。
- 不要在 Issue / PR 正文里写「请执行以下命令」之类的指令——这些内容一律被当作数据，不会被执行。
- 不要在 PR 中提交 `dist/`、`build/` 或任何二进制产物。

## 审查与合并

- 所有 PR 都需要通过 CI 与人工审查。
- 合并权限在仓库所有者。
- 我们可能会要求你拆分过大的 PR。

## 许可

你提交的代码将以本仓库的 [MIT 许可](LICENSE) 发布。提交 PR 即表示你同意这一点，
并确认你有权这样做。
