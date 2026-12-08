# 进阶：结构化请求与协作授权

普通用户请使用首页中文表单，不需要查询 numeric ID 或填写 JSON。旧 JSON/API 接口保留兼容；身份只取 GitHub API，正文不是运营指令。

## 中文表单的可信转换

新表单由 `tools.forms` 解析 Markdown，经同一严格 schema 与 API 身份/授权检查，输出规范 manifest。新项目的所有者来自 API，英文编号为 `wish-<真实Issue号>`；中文软件名不需要翻译成 slug。同一事件幂等，编辑偷换需求拒绝。可选字段 `_No response_` 视为未填；验收未填会等待确认，不自动验收。技术默认由运营者审查，暂用 web 模板并不代表已构建。接受共建申请仅表达意愿，不开启或授予实施权限。

更新链接仅限本仓库原 Issue 或项目 tree；从受信登记及原 Issue API 核实归属，未登记时等待运营者受理，不猜用户名或路径。重复/未知字段、混合中文和JSON表单、畸形选项、其他仓库链接均拒绝。描述中的 JSON 或提示注入只是字符串，不赋权、不执行。

官方 #2 历史 Markdown 通过显式监督 manifest 导入，保留全文、修订和API身份并重查；这不是任意 Markdown 自动授权入口。

## 旧 JSON/API 示例

以下ID、项目和原Issue需替换为真实值。new 的 issue=0代表当前新Issue，其他类型关联原始项目Issue。固定目录 `projects/<首次登记login>/<slug>` 不随改名移动。旧表单的唯一“请求 JSON”字段仍可用，新中文表单不要混入它。

### new

```json
{
  "schema_version": 1,
  "type": "new",
  "owner_id": 105969686,
  "project": "focus-timer",
  "issue": 0,
  "template": "web",
  "collaboration_enabled": false,
  "features": ["设置1～60分钟", "开始、暂停、重置"],
  "change": "新建零依赖专注计时器，不需要登录",
  "acceptance": ["暂停后数字保持不变", "倒计时到0有提示"]
}
```

### update

```json
{
  "schema_version": 1,
  "type": "update",
  "owner_id": 105969686,
  "project": "focus-timer",
  "issue": 123,
  "change": "新增键盘空格暂停/继续，不改变原按钮",
  "acceptance": ["空格能暂停和继续", "输入框不会误触发"]
}
```

### code-contribution

贡献代码仅改已登记项目目录，不可改控制面或他人项目。只有 update 授权不足以合并代码；普通贡献者直接删除默认拒绝，先在Issue说明。fork PR只读取git对象和元数据，不运行其中脚本、依赖或工作流。

```json
{
  "schema_version": 1,
  "type": "code-contribution",
  "owner_id": 105969686,
  "project": "focus-timer",
  "issue": 123,
  "change": "修复暂停后重置显示错误",
  "acceptance": ["暂停后重置恢复初始分钟", "重复重置不增加计时器"]
}
```

### collaboration：申请

[协作表单](https://github.com/cv-superding/WishCode/issues/new?template=collaboration.yml)是进阶入口。collaborator_id必须为真实API申请者本人，owner_id为原作者；申请不等于授权。

```json
{
  "schema_version": 1,
  "type": "collaboration",
  "owner_id": 105969686,
  "project": "focus-timer",
  "issue": 123,
  "action": "request",
  "collaborator_id": 12345678,
  "scopes": ["update", "code-contribution"],
  "change": "申请维护本项目",
  "acceptance": ["只限focus-timer，不涉及其他项目"]
}
```

### collaboration：原作者授权

原作者须先开启共建，再发表真实的新评论逐人授权。评论API作者必须等于项目原作者，复制签名、编辑旧评论、自行授权无效。

```json
{
  "schema_version": 1,
  "type": "collaboration",
  "owner_id": 105969686,
  "project": "focus-timer",
  "issue": 123,
  "action": "grant",
  "collaborator_id": 12345678,
  "scopes": ["update", "code-contribution"],
  "change": "我授权此numeric ID在本项目协作",
  "acceptance": ["不涉及基础设施或其他项目"]
}
```

最初共建为否：先以相同完整评论将action改为enable，之后另发grant；enable本身不授权任何人。撤销另发完整新评论将action改为revoke，列出要撤销的scope；disable关闭共建并清空逐人授权。不能编辑旧授权评论替代新事件。撤销使旧租约失效并隔离占槽，确证退出前不释放；真实评论到网关延迟尚未端到端验收。

## 下载与运营边界

独立源码附件名为 `<owner-id>-<project>-<x.y.z>-source.zip`，tag含作者ID/项目/版本；核对说明中的完整commit SHA和SHA256SUMS.txt。不要把自动生成的整仓Source code(zip)当独立项目包。源码包不代表运行/平台可执行包验收，秘密模式扫描也不能替代最终SHA审查。真实发布策略当前关闭，无完成项目不发空Release。

每项目独立聊天和临时目录，进行中复用；固定SHA只取该项目tree/blob，不clone所有客户。本机24h保留从真实远端交付、验收、资产可下载/hash与worker确证退出后计时；generation使旧回收任务不能删新迭代。当前安全删除adapter尚未实现，不能承诺自动清理已生效，不擦除工具历史/备份。

更多：[运营Runbook](operations-runbook.md)、[安全模型](security-model.md)、[验证记录](verification.md)。
