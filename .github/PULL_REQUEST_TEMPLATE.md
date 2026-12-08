## 关联项目与请求 JSON

从 README 的 code-contribution 示例复制以下 JSON 并替换真实信息，不加代码围栏。
owner_id 为原作者，issue 为原项目 Issue；PR API 作者才是实施者，不以正文声明授权。

### 请求 JSON

{
  "schema_version": 1,
  "type": "code-contribution",
  "owner_id": 105969686,
  "project": "my-tool",
  "issue": 2,
  "change": "修复暂停后重置错误",
  "acceptance": ["暂停后点击重置恢复初始值"]
}

### 验证与范围

- [ ] 只修改受信 registry 登记的原作者/project 目录，没有改控制面或他人项目。
- [ ] 我是原作者或已获得该项目 code-contribution 范围授权。
- [ ] 没有提交秘密、二进制、符号链接、submodule、依赖缓存。
- [ ] 已写清测试证据及平台；未运行或缺安全沙箱就如实写“未验证”。

公众 PR 不在持有凭据的主机运行；CI 范围通过不等于运行安全。基础设施 PR 仅仓库所有者/可信维护者按安全策略处理，需明确说明，不假装普通项目贡献。
