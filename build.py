#!/usr/bin/env python3
"""构建入口。

    python build.py            # 编译当前平台
    python build.py all        # 编译所有「本机能编的」（跨平台靠 CI）
    python build.py linux      # 指定目标
    python build.py --clean    # 先清理

PyInstaller 不支持交叉编译：Windows 产物必须在 Windows 上编，反之亦然。
所以 `all` 在本机只会编出本平台那一份，另一个交给 .github/workflows/build.yml。
"""

from __future__ import annotations

import os
import platform
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
DIST = ROOT / "dist"
WORK = ROOT / "build" / "tmp"

TARGETS = {
    "linux": {"spec": "build/linux.spec", "host": "linux", "out": "mytool-linux-amd64"},
    "windows": {"spec": "build/windows.spec", "host": "windows", "out": "mytool-windows-amd64.exe"},
}


def host_target() -> str:
    if sys.platform == "win32":
        return "windows"
    if sys.platform.startswith("linux"):
        return "linux"
    return "unknown"


def ensure_pyinstaller() -> bool:
    try:
        import PyInstaller  # noqa: F401

        return True
    except ImportError:
        print("[!] 缺少 PyInstaller，尝试安装...")
        r = subprocess.run([sys.executable, "-m", "pip", "install", "pyinstaller"],
                           capture_output=True, text=True)
        if r.returncode != 0:
            print(r.stdout[-800:], r.stderr[-800:])
            return False
        return True


def build(target: str, clean: bool = False) -> int:
    spec = TARGETS[target]
    if spec["host"] != host_target():
        print(f"[!] 跳过 {target}：PyInstaller 不能交叉编译，"
              f"需要在 {spec['host']} 上执行（或用 GitHub Actions）")
        return 1

    if clean:
        for d in (DIST, WORK):
            shutil.rmtree(d, ignore_errors=True)

    # 注意：给定 .spec 时不能再传 --specpath（PyInstaller 会直接报错）
    cmd = [
        sys.executable, "-m", "PyInstaller", spec["spec"],
        "--noconfirm",
        "--distpath", str(DIST),
        "--workpath", str(WORK),
    ]
    print(f"[*] {platform.system()} 编译 {target}: {' '.join(cmd[3:])}")
    r = subprocess.run(cmd, cwd=str(ROOT))
    if r.returncode != 0:
        print(f"[x] {target} 编译失败")
        return r.returncode

    out = DIST / spec["out"]
    if out.exists():
        size = out.stat().st_size / 1024 / 1024
        print(f"[+] {out}  ({size:.1f} MB)")
        return 0
    print(f"[!] 预期产物不存在: {out}")
    return 1


def main() -> int:
    args = [a for a in sys.argv[1:] if not a.startswith("-")]
    clean = "--clean" in sys.argv
    if not ensure_pyinstaller():
        return 1

    targets = args or [host_target()]
    if targets == ["all"]:
        targets = list(TARGETS)

    rc = 0
    for t in targets:
        if t not in TARGETS:
            print(f"[x] 未知目标: {t}（可选 {', '.join(TARGETS)}）")
            rc = 2
            continue
        rc |= build(t, clean=clean)

    if rc and host_target() != "windows" and "windows" in targets:
        print("\n[提示] Windows 产物请走 CI：push 后由 .github/workflows/build.yml 出包")
    return rc


if __name__ == "__main__":
    raise SystemExit(main())
