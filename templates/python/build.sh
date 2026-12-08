#!/usr/bin/env bash
# {{PROJECT_SLUG}} Linux/macOS 构建入口。
# 需要：Python 3.10+ 与 pip。产物输出到 dist/，dist 不提交到仓库。
set -euo pipefail

cd "$(dirname "$0")"

PYTHON="${PYTHON:-python3}"

echo "[1/3] 安装依赖..."
"$PYTHON" -m pip install --upgrade pip >/dev/null
"$PYTHON" -m pip install -r requirements.txt
"$PYTHON" -m pip install pyinstaller

echo "[2/3] 运行测试..."
"$PYTHON" -m pytest -q

echo "[3/3] 打包..."
"$PYTHON" -m PyInstaller --noconfirm --clean --onefile --name {{PROJECT_SLUG}} \
  --distpath dist --workpath build src/main.py

echo
echo "完成：dist/{{PROJECT_SLUG}}"
echo "注意：PyInstaller 产物是平台相关的，不能跨平台通用。"
