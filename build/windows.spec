# -*- mode: python ; coding: utf-8 -*-
"""Windows 产物：只含 windows/ 包，不含 linux/ 一个字节。"""

import os

ROOT = os.path.abspath(os.path.join(SPECPATH, ".."))

a = Analysis(
    [os.path.join(ROOT, "windows", "bin.py")],
    pathex=[ROOT],
    binaries=[],
    datas=[(os.path.join(ROOT, "windows", "templates"), "windows/templates")],
    hiddenimports=[],
    hookspath=[],
    runtime_hooks=[],
    excludes=[
        "linux", "linux.tasks", "linux.ctx", "linux.profile",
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
    name="mytool-windows-amd64",
    debug=False,
    strip=False,
    upx=False,
    console=True,
    disable_windowed_traceback=False,
)
