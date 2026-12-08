#!/usr/bin/env bash
# {{PROJECT_SLUG}} Linux/macOS 构建入口。产物输出到 dist/，dist 不提交。
set -euo pipefail

cd "$(dirname "$0")"

echo "[1/3] 运行测试..."
go test ./...

echo "[2/3] 静态检查..."
go vet ./...

echo "[3/3] 编译（CGO 关闭，尽量静态链接）..."
mkdir -p dist
CGO_ENABLED=0 go build -trimpath -ldflags "-s -w" \
  -o "dist/{{PROJECT_SLUG}}" ./cmd/app

echo
echo "完成：dist/{{PROJECT_SLUG}}"
echo "注意：CGO_ENABLED=0 并不等于\"完全无依赖\"，仅在无 cgo 依赖时成立。"
