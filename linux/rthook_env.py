"""PyInstaller 运行时钩子：还原 LD_LIBRARY_PATH，避免污染子进程。

PyInstaller 的 Linux bootloader 会把 _MEIPASS 插到 LD_LIBRARY_PATH 前面，让打包的
.so 优先于系统库。这对 Python 本体没问题，但我们启动的 bash / apt / dpkg 也会
继承这份环境，dpkg-deb 一旦加载到打包版 liblzma.so.5 就报
`version 'XZ_5.4' not found`，apt 直接装不上任何包。

bootloader 会把启动前的原值存在 LD_LIBRARY_PATH_ORIG 里，这里在进程启动后还原，
只影响之后创建的子进程（Python 已经加载完自己的库，不受影响）。
"""

import os
import sys

if getattr(sys, "frozen", False):
    _orig = os.environ.get("LD_LIBRARY_PATH_ORIG")
    if _orig is None:
        os.environ.pop("LD_LIBRARY_PATH", None)
    else:
        os.environ["LD_LIBRARY_PATH"] = _orig
