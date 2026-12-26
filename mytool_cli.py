"""pip 安装入口：按当前平台分派到 linux/ 或 windows/，两者互不 import。"""

from __future__ import annotations

import sys


def main() -> int:
    if sys.platform == "win32":
        from windows.bin import main as _main
    else:
        from linux.bin import main as _main
    return _main()


if __name__ == "__main__":
    raise SystemExit(main())
