# tools/ 说明

## validator —— 静态安全验证器

**属性**：纯标准库、无网络、无凭据、只读、失败关闭。

### 命令行

```bash
# 校验策略文件自身一致性
python -m tools.validator.cli --self-check --repo-root .

# 校验一份变更描述
python -m tools.validator.cli --input change.json --repo-root .

# 机器可读输出
python -m tools.validator.cli --input change.json --json
```

退出码：`0` 通过 / `1` 拒绝 / `2` 用法或读取错误。

### 输入 schema（`schema_version: 1`）

```json
{
  "schema_version": 1,
  "repository": {
    "id": 1488552932,
    "node_id": "R_kgDOWLmD5A",
    "owner": { "id": 105969686, "login": "cv-superding" }
  },
  "base": { "branch": "main", "sha": "<40 hex>" },
  "head": { "sha": "<40 hex>" },
  "author": { "id": 105969686, "login": "cv-superding" },
  "files": [
    {
      "path": "projects/alice/hello/src/main.py",
      "status": "modified",
      "mode": "100644"
    }
  ],
  "limits": { "max_files": 500 }
}
```

字段约束：

| 字段 | 类型 | 说明 |
| --- | --- | --- |
| `repository.id` | 正整数 | **必需**。immutable ID，不是名字 |
| `repository.node_id` | 字符串 | 可选，提供时一并比对 |
| `repository.owner.id` | 正整数 | **必需** |
| `base.branch` | 字符串 | 必须在 `policy/repo.json` 的 `allowed_base_branches` 内 |
| `author.id` | 正整数 | **必需**。`bool` 会被拒绝 |
| `files[].path` | 非空字符串 | 仓库相对路径，正斜杠 |
| `files[].status` | 枚举 | `added`/`modified`/`removed`/`renamed`/`copied` |
| `files[].mode` | 字符串 | git file mode；`120000`/`160000` 直接拒绝 |
| `files[].previous_path` | 字符串 | `renamed` 时必需 |

**schema 校验是手写的**，没有引入第三方库，避免供应链风险。

### 判定顺序

1. schema 校验（失败即返回，不再继续）
2. 仓库 immutable ID / node_id / owner ID 比对
3. base 分支白名单
4. 作者身份解析（未登记 → 拒绝）
5. 文件数量上限
6. 路径安全（含跨文件大小写冲突）
7. 逐文件归属判定（按角色）
8. 权限面改动检查
9. registry 自引用检查

任何一步产生 `fatal` 或 `deny` 级违规，最终结论都是 `REJECT`。

### 角色

| 角色 | 可修改 |
| --- | --- |
| `owner` | 一切 |
| `maintainer` | `projects/` 下任意项目 + 非权限面基础设施；**不能**改 `policy/`、`registry/` |
| `contributor` | 仅 `projects/<本人 login>/<已登记 slug>/`；不能删除文件 |

未登记 = 无角色 = 拒绝。

## ci/make_payload.py

把 `git diff --raw -z` 的输出转成上面的输入 JSON。

**只读 git 元数据，不执行 PR 代码。** 使用 `-z` 是因为默认输出会对特殊字符做
C 风格转义，可能把恶意路径"美化"。

```bash
python tools/ci/make_payload.py \
  --base-sha origin/main --head-sha HEAD \
  --branch main \
  --author-id 42 --author-login alice \
  --repo-id 1488552932 --owner-id 105969686 \
  --out change.json
```

## scaffold.py

生成 `projects/<login>/<slug>/` 骨架。复用 validator 的 login/slug/路径规则。

```bash
python tools/scaffold.py \
  --login alice --slug hello --platform python \
  --owner-id 42 --description "示例项目" \
  --register
```

- `--register` 会写入 `registry/projects.json`（调用方必须已有 owner 权限）
- 目标目录已存在时默认拒绝，需 `--force`
- 生成前做两次路径校验，并确认目标在 `projects/` 之内
- 不做网络请求，不执行模板内容
