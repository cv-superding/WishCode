// 生产构建：把静态资源复制到 dist/。无第三方依赖，不需要网络。
// 测试文件与脚本不会进入 dist。
import { cp, mkdir, readdir, rm } from "node:fs/promises";
import { dirname, join, relative } from "node:path";
import { fileURLToPath } from "node:url";

const root = dirname(dirname(fileURLToPath(import.meta.url)));
const dist = join(root, "dist");

const EXCLUDED = /(^|[/\\])(scripts|node_modules|dist|build)([/\\]|$)|\.test\.[cm]?js$/;

async function copyTree(src, dst) {
  for (const entry of await readdir(src, { withFileTypes: true })) {
    const from = join(src, entry.name);
    const to = join(dst, entry.name);
    const rel = relative(root, from).split("\\").join("/");
    if (EXCLUDED.test(rel) || EXCLUDED.test(entry.name)) continue;
    if (entry.isDirectory()) {
      await mkdir(to, { recursive: true });
      await copyTree(from, to);
    } else if (entry.isFile()) {
      await cp(from, to);
    }
    // 符号链接与其他类型一律跳过：不进入构建产物
  }
}

await rm(dist, { recursive: true, force: true });
await mkdir(dist, { recursive: true });
await cp(join(root, "index.html"), join(dist, "index.html"));
await mkdir(join(dist, "src"), { recursive: true });
await copyTree(join(root, "src"), join(dist, "src"));

console.log(`built -> ${dist}`);
