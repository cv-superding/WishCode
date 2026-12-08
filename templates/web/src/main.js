// {{PROJECT_SLUG}} 前端入口。由 WishCode 生成的骨架。
//
// 纯函数与 DOM 挂载分开：这样在 Node 里可以直接测试逻辑，
// 不需要模拟浏览器环境。

export function greet(name) {
  return `Hello, ${name}!`;
}

/** 把结果写入页面。仅在浏览器中调用。 */
export function mount(doc = globalThis.document) {
  if (!doc) return false;
  const out = doc.getElementById("out");
  if (!out) return false;
  out.textContent = greet("WishCode");
  return true;
}

// 在浏览器中自动挂载；在 Node 测试环境中静默跳过。
if (typeof globalThis.document !== "undefined") {
  mount();
}
