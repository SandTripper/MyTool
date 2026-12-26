"""Windows 探测：版本、SKU、管理员、winget、激活状态。"""

from __future__ import annotations

import ctypes
import os
import platform
import shutil
from dataclasses import dataclass, field
from typing import Dict, List


def _is_admin() -> bool:
    try:
        return bool(ctypes.windll.shell32.IsUserAnAdmin())  # type: ignore[attr-defined]
    except Exception:
        return False


def _reg(path: str, name: str) -> str:
    try:
        import winreg  # noqa: WPS433

        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, path) as k:
            return str(winreg.QueryValueEx(k, name)[0])
    except Exception:
        return ""


@dataclass
class Profile:
    edition: str = ""
    display_version: str = ""
    build: str = ""
    arch: str = ""
    computer: str = ""
    user: str = ""
    is_admin: bool = False
    has_winget: bool = False
    has_powershell: bool = True
    product_name: str = ""
    tags: List[str] = field(default_factory=list)

    def label(self) -> str:
        extra = []
        if self.is_admin:
            extra.append("admin")
        if self.edition:
            extra.append(self.edition)
        return f"Windows {self.display_version} (build {self.build})" + (
            f" [{','.join(extra)}]" if extra else "")

    def as_dict(self) -> Dict[str, object]:
        return {k: getattr(self, k) for k in self.__dataclass_fields__}


def detect() -> Profile:
    p = Profile(
        edition=_reg(r"SOFTWARE\Microsoft\Windows NT\CurrentVersion", "EditionID"),
        display_version=_reg(r"SOFTWARE\Microsoft\Windows NT\CurrentVersion", "DisplayVersion"),
        build=_reg(r"SOFTWARE\Microsoft\Windows NT\CurrentVersion", "CurrentBuildNumber"),
        product_name=_reg(r"SOFTWARE\Microsoft\Windows NT\CurrentVersion", "ProductName"),
        arch=platform.machine(),
        computer=os.environ.get("COMPUTERNAME", ""),
        user=os.environ.get("USERNAME", ""),
        is_admin=_is_admin(),
        has_winget=bool(shutil.which("winget")),
        has_powershell=bool(shutil.which("powershell") or shutil.which("pwsh")),
    )
    tags = ["windows"]
    if p.edition:
        tags.append(p.edition.lower())
    if p.is_admin:
        tags.append("admin")
    p.tags = tags
    return p


_CACHE = None


def get() -> Profile:
    global _CACHE
    if _CACHE is None:
        _CACHE = detect()
    return _CACHE
