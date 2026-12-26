# -*- mode: python ; coding: utf-8 -*-
"""Linux 产物：只含 linux/ 包，不含 windows/ 一个字节。"""

import os

ROOT = os.path.abspath(os.path.join(SPECPATH, ".."))

a = Analysis(
    [os.path.join(ROOT, "linux", "bin.py")],
    pathex=[ROOT],
    binaries=[],
    datas=[(os.path.join(ROOT, "linux", "templates"), "linux/templates")],
    hiddenimports=[],
    hookspath=[],
    # 还原 LD_LIBRARY_PATH，防止子进程（apt / dpkg-deb）加载到打包的 liblzma.so.5
    runtime_hooks=[os.path.join(ROOT, "linux", "rthook_env.py")],
    excludes=[
        "windows", "windows.app", "windows.tasks", "windows.ctx", "windows.profile",
        "tkinter", "unittest", "pydoc", "test", "distutils", "setuptools", "pip",
    ],
    noarchive=False,
)

pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.datas,
    [],
    name="mytool-linux-amd64",
    debug=False,
    bootloader_ignore_signals=False,
    strip=True,
    upx=False,
    console=True,
    disable_windowed_traceback=False,
)
