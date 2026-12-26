"""资源读取：兼容源码运行与 PyInstaller onefile 解包目录。"""

from __future__ import annotations

import sys
from pathlib import Path


def templates_dir() -> Path:
    base = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent.parent))
    for cand in (base / "linux" / "templates", Path(__file__).resolve().parent / "templates"):
        if cand.is_dir():
            return cand
    return Path(__file__).resolve().parent / "templates"


def read(name: str) -> str:
    return (templates_dir() / name).read_text(encoding="utf-8")
