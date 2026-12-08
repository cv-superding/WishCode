"""WishCode 静态安全验证器。

设计约束：
* 纯标准库，无网络、无凭据、无子进程执行外部代码。
* 只读：不做任何写操作。
* 失败关闭（fail-closed）：任何无法判定的输入都判为 REJECT。

用法见 tools/README.md。
"""

__all__ = ["__version__"]

__version__ = "1.0.0"
