"""绝对路径可信入口；使用 python -I，避免从客户cwd导入同名模块。"""
from pathlib import Path
import sys

# 只加入本脚本所属的已审查基础设施checkout，不加入调用者cwd。
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from tools.gateway import main

if __name__ == '__main__':
    raise SystemExit(main())
