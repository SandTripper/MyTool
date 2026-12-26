"""发行版探测：Linux 侧自己的事，不看 Windows。"""

from __future__ import annotations

import os
import shutil
from dataclasses import dataclass, field
from typing import Dict, List


def _read(path: str) -> str:
    try:
        with open(path, "r", encoding="utf-8", errors="replace") as fh:
            return fh.read()
    except OSError:
        return ""


def _os_release() -> Dict[str, str]:
    data: Dict[str, str] = {}
    for line in _read("/etc/os-release").splitlines():
        if "=" in line:
            k, v = line.split("=", 1)
            data[k.strip()] = v.strip().strip('"').strip("'")
    return data


def _in_container() -> bool:
    if os.path.exists("/.dockerenv") or os.path.exists("/run/.containerenv"):
        return True
    cg = _read("/proc/1/cgroup")
    return any(m in cg for m in ("docker", "kubepods", "lxc", "containerd", "podman"))


@dataclass
class Profile:
    distro_id: str = ""
    distro_name: str = ""
    version: str = ""
    codename: str = ""
    kernel: str = ""
    arch: str = ""
    is_wsl: bool = False
    is_container: bool = False
    is_root: bool = False
    has_systemd: bool = False
    has_apt: bool = False
    has_dnf: bool = False
    has_pacman: bool = False
    shell: str = ""
    tags: List[str] = field(default_factory=list)

    def label(self) -> str:
        extra = []
        if self.is_wsl:
            extra.append("WSL")
        if self.is_container:
            extra.append("container")
        if self.is_root:
            extra.append("root")
        base = f"{self.distro_name} {self.version}".strip() or "Linux"
        return base + (f" [{','.join(extra)}]" if extra else "")

    def as_dict(self) -> Dict[str, object]:
        return {k: getattr(self, k) for k in self.__dataclass_fields__}


def detect() -> Profile:
    osr = _os_release()
    kernel = os.uname().release
    p = Profile(
        distro_id=osr.get("ID", "").lower(),
        distro_name=osr.get("PRETTY_NAME", ""),
        version=osr.get("VERSION_ID", ""),
        codename=osr.get("VERSION_CODENAME", ""),
        kernel=kernel,
        arch=os.uname().machine,
        is_wsl=("microsoft" in kernel.lower()) or bool(os.environ.get("WSL_DISTRO_NAME")),
        is_container=_in_container(),
        is_root=(os.geteuid() == 0),
        has_systemd=os.path.isdir("/run/systemd/system"),
        has_apt=bool(shutil.which("apt-get")),
        has_dnf=bool(shutil.which("dnf")),
        has_pacman=bool(shutil.which("pacman")),
        shell=os.environ.get("SHELL", ""),
    )
    tags = ["linux"]
    if p.distro_id:
        tags.append(p.distro_id)
    if p.has_apt:
        tags.append("debian")
    if p.has_dnf:
        tags.append("rhel")
    if p.has_systemd:
        tags.append("systemd")
    if p.is_wsl:
        tags.append("wsl")
    if p.is_container:
        tags.append("container")
    if p.is_root:
        tags.append("root")
    p.tags = tags
    return p


_CACHE = None


def get() -> Profile:
    global _CACHE
    if _CACHE is None:
        _CACHE = detect()
    return _CACHE
