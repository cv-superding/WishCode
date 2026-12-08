#!/bin/sh
# 仅提供源码打包入口；静态开发阶段未执行，不安装任何依赖。
set -eu
# 保留逻辑路径，让打包器能识别并拒绝 build 目录自身的链接。
SCRIPT_DIR=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd -L)
if command -v python3 >/dev/null 2>&1; then
  exec python3 -I "$SCRIPT_DIR/package.py"
fi
if command -v python >/dev/null 2>&1; then
  exec python -I "$SCRIPT_DIR/package.py"
fi
printf '%s\n' '源码打包需要 Python 3.10 或更高版本；脚本不会安装依赖。' >&2
printf '%s\n' '玩游戏不需要 Python：完整解压后用浏览器打开 src/index.html。' >&2
exit 1
