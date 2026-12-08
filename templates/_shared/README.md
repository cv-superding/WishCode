# {{PROJECT_SLUG}}

{{PROJECT_DESCRIPTION}}

由 [WishCode](https://github.com/cv-superding/WishCode) 生成的项目骨架。

## 构建

| 平台 | 入口 | 产物 |
| --- | --- | --- |
| Windows | `build.bat` | Python/Go 为平台产物，Web 为静态文件 |
| Linux / macOS | `build.sh` | Python/Go 为平台产物，Web 为静态文件 |

本源码包不等于已验证可执行包；运行/构建会执行项目代码，只在自己确认安全的环境操作。
Python 需 Python 与构建依赖，Go 需 Go 工具链，Web 需 Node 构建静态文件；README 应按最终项目补齐版本、命令和实际验收证据。

`dist/` 与 `build/` 是生成目录，**不提交到仓库**。

## 开发

```bash
# 运行测试
#   Python:  python -m pytest -q
#   Go:      go test ./...
#   Web:     npm test
```

## 许可

本项目默认采用 MIT 许可：https://github.com/cv-superding/WishCode/blob/main/LICENSE 。交付时应在项目目录包含 LICENSE 副本，以便脱离仓库使用。

## 状态

- 所有者：@{{OWNER_LOGIN}}（GitHub user id `{{OWNER_ID}}`）
- 平台：{{PLATFORM}}
- 生成的骨架只包含最小可运行示例，**不是**完整功能实现。
