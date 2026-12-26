"""Windows 执行上下文：PowerShell、UAC 提权、注册表、幂等写入。

和 Linux 那份长得像，但不共享一行代码 —— 两边改动互不牵连。
"""

from __future__ import annotations

import ctypes
import datetime as _dt
import json
import os
import subprocess
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Union

from windows import ui
from windows.profile import detect

NO_WINDOW = 0x08000000  # CREATE_NO_WINDOW


class CommandFailed(RuntimeError):
    def __init__(self, cmd: str, code: int, out: str, err: str):
        super().__init__(f"命令失败({code}): {cmd}\n{(err or out).strip()}")
        self.cmd, self.code, self.out, self.err = cmd, code, out, err


@dataclass
class Res:
    cmd: str
    code: int = 0
    out: str = ""
    err: str = ""

    @property
    def ok(self) -> bool:
        return self.code == 0

    @property
    def text(self) -> str:
        return (self.out or self.err).strip()


def _log_dir() -> Path:
    base = Path(os.environ.get("LOCALAPPDATA", str(Path.home()))) / "mytool" / "logs"
    base.mkdir(parents=True, exist_ok=True)
    return base


@dataclass
class Ctx:
    profile: Any = None
    dry_run: bool = False
    yes: bool = False
    verbose: bool = False
    workdir: Optional[Path] = None
    log_path: Optional[Path] = None
    results: List[Dict[str, Any]] = field(default_factory=list)

    def __post_init__(self):
        if self.profile is None:
            self.profile = detect()
        if self.log_path is None:
            ts = _dt.datetime.now().strftime("%Y%m%d-%H%M%S")
            self.log_path = _log_dir() / f"mytool-{ts}.log"

    # ---------- 输出 ----------
    def _log(self, line: str) -> None:
        try:
            with open(str(self.log_path), "a", encoding="utf-8") as fh:
                fh.write(line + "\n")
        except OSError:
            pass

    def say(self, msg: str = "") -> None:
        print(msg)
        self._log(msg)

    def info(self, msg: str) -> None:
        ui.info(msg); self._log("[info] " + msg)

    def ok(self, msg: str) -> None:
        ui.ok(msg); self._log("[ok] " + msg)

    def warn(self, msg: str) -> None:
        ui.warn(msg); self._log("[warn] " + msg)

    def err(self, msg: str) -> None:
        ui.err(msg); self._log("[err] " + msg)

    def dry(self, msg: str) -> None:
        ui.dry(msg); self._log("[dry] " + msg)

    def skip(self, msg: str) -> None:
        ui.skip(msg); self._log("[skip] " + msg)

    # ---------- 权限 ----------
    @property
    def is_admin(self) -> bool:
        return bool(self.profile.is_admin)

    def confirm(self, question: str, default: bool = False) -> bool:
        if self.yes:
            return True
        if not sys.stdin.isatty():
            ui.err(f"需要交互确认: {question}")
            ui.info("非终端环境下请加 -y 明确表示同意")
            raise SystemExit(3)
        return ui.confirm(question, default=default)

    def require_admin(self, reason: str = "") -> bool:
        if self.is_admin:
            return True
        ui.err("需要管理员权限" + (f"：{reason}" if reason else ""))
        ui.info("请右键「以管理员身份运行」后重试，或从这里提升：")
        ui.info(f'  Start-Process powershell -Verb RunAs -ArgumentList "-NoExit","{sys.executable}"')
        return False

    # ---------- 执行 ----------
    def run(self, argv: Union[str, Sequence[str]], *, check: bool = False,
            capture: bool = True, cwd=None, timeout: Optional[int] = None,
            quiet: bool = False) -> Res:
        args = [argv] if isinstance(argv, str) else [str(a) for a in argv]
        printable = subprocess.list2cmdline(args)

        if self.dry_run:
            if not quiet:
                self.dry(printable)
            self._log("[dry-cmd] " + printable)
            return Res(cmd=printable)

        if self.verbose and not quiet:
            print(ui.dim("  > " + printable))
        self._log("[cmd] " + printable)

        creation = NO_WINDOW if not sys.stdout.isatty() else 0
        try:
            proc = subprocess.run(
                args, cwd=str(cwd or self.workdir or os.getcwd()),
                capture_output=capture, text=True, timeout=timeout,
                creationflags=creation,
            )
            res = Res(cmd=printable, code=proc.returncode,
                      out=proc.stdout or "", err=proc.stderr or "")
        except FileNotFoundError as exc:
            res = Res(cmd=printable, code=127, err=str(exc))
        except subprocess.TimeoutExpired:
            res = Res(cmd=printable, code=124, err=f"超时 {timeout}s")

        self._log(f"[rc={res.code}] {printable}")
        if self.verbose and res.text and not quiet:
            for line in res.text.splitlines()[:15]:
                print(ui.dim("    " + line))
        if check and not res.ok:
            raise CommandFailed(printable, res.code, res.out, res.err)
        return res

    def ps(self, script: str, *, check: bool = False, capture: bool = True,
           timeout: Optional[int] = None, quiet: bool = False) -> Res:
        """执行 PowerShell 片段，输出强制 UTF-8。"""
        wrapper = "$ErrorActionPreference='Stop';" \
                  "[Console]::OutputEncoding=[Text.Encoding]::UTF8;" + script
        return self.run(
            ["powershell", "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass",
             "-Command", wrapper],
            check=check, capture=capture, timeout=timeout, quiet=quiet,
        )

    def out(self, cmd_or_script: Union[str, Sequence[str]], shell: bool = False, **kw) -> str:
        res = self.ps(cmd_or_script, **kw) if shell or isinstance(cmd_or_script, str) \
            else self.run(cmd_or_script, **kw)
        return res.out.strip()

    def has(self, exe: str) -> bool:
        import shutil

        return shutil.which(exe) is not None

    def ok_cmd(self, cmd_or_script, shell: bool = False, **kw) -> bool:
        if self.dry_run:
            return False
        res = self.ps(cmd_or_script, **kw) if shell or isinstance(cmd_or_script, str) \
            else self.run(cmd_or_script, **kw)
        return res.ok

    # ---------- 文件 ----------
    def write_text(self, path: Union[str, Path], content: str, *,
                   encoding: str = "utf-8", backup: bool = False) -> bool:
        p = Path(path)
        old = ""
        if p.exists():
            try:
                old = p.read_text(encoding=encoding, errors="replace")
            except OSError:
                old = ""
            if old == content:
                self.skip(f"未变更 {p}")
                return False
        if self.dry_run:
            self.dry(f"写 {p}")
            return True
        if backup and p.exists():
            ts = _dt.datetime.now().strftime("%Y%m%d%H%M%S")
            p.replace(p.with_suffix(p.suffix + f".bak.{ts}"))
        p.parent.mkdir(parents=True, exist_ok=True)
        # Windows 记事本/PS 都吃 utf-8-sig 更稳
        p.write_text(content, encoding=encoding)
        self.ok(f"写入 {p}")
        self._log(f"[write] {p}")
        return True

    # ---------- 注册表 ----------
    def reg_get(self, path: str, name: str):
        if self.dry_run:
            return None
        try:
            import winreg

            with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, path) as k:
                return winreg.QueryValueEx(k, name)[0]
        except Exception:
            return None

    def reg_set(self, path: str, name: str, value, kind: str = "dword") -> bool:
        """kind: dword | string | qword | expand"""
        if self.dry_run:
            self.dry(f'reg add "HKLM\\{path}" /v {name} /t REG_{kind.upper()} /d {value} /f')
            return True
        if not self.is_admin:
            self.err(f"需要管理员权限才能写 HKLM\\{path}")
            return False
        try:
            import winreg

            types = {"dword": winreg.REG_DWORD, "string": winreg.REG_SZ,
                     "qword": winreg.REG_QWORD, "expand": winreg.REG_EXPAND_SZ}
            with winreg.CreateKeyEx(winreg.HKEY_LOCAL_MACHINE, path, 0,
                                    winreg.KEY_SET_VALUE) as k:
                winreg.SetValueEx(k, name, 0, types.get(kind, winreg.REG_DWORD), value)
            self.ok(f"注册表 HKLM\\{path}\\{name} = {value}")
            return True
        except Exception as exc:  # noqa: BLE001
            self.err(f"注册表写入失败: {exc}")
            return False

    # ---------- 服务/状态 ----------
    def service_exists(self, name: str) -> bool:
        if self.dry_run:
            return False
        return self.ok_cmd(["sc.exe", "query", name], quiet=True)

    def record(self, name: str, payload: Dict[str, Any]) -> None:
        self.results.append({"task": name, **payload})

    def dump_json(self) -> str:
        return json.dumps(
            {"platform": getattr(self.profile, "as_dict", lambda: {})(),
             "dry_run": self.dry_run, "results": self.results},
            ensure_ascii=False, indent=2, default=str,
        )


def make_ctx(dry_run=False, yes=False, verbose=False, workdir=None) -> Ctx:
    return Ctx(profile=detect(), dry_run=dry_run, yes=yes, verbose=verbose,
               workdir=Path(workdir) if workdir else None)
