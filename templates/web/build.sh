#!/bin/sh
# 仅在已确认安全的环境执行项目构建。
set -eu
cd "$(dirname "$0")"
node scripts/build.mjs
