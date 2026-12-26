"""Linux 执行上下文：命令、sudo、幂等写文件、日志。

设计原则：这里只写 Linux 的做法。sudo、apt 查包、systemctl 判断，写死也无所谓。
"""

from __future__ import annotations

import datetime as _dt
import json
import os
import shlex
import subprocess
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Union

from linux import ui
from linux.profile import detect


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
    base = Path(os.environ.get("XDG_STATE_HOME", str(Path.home() / ".local" / "state")))
    d = base / "mytool" / "logs"
    d.mkdir(parents=True, exist_ok=True)
    return d


@dataclass
class Ctx:
    profile: Any = None
    dry_run: bool = False          # 默认真跑，--dry-run 才只看不干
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

    # ---------- 日志 ----------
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
        ui.info(msg)
        self._log("[info] " + msg)

    def ok(self, msg: str) -> None:
        ui.ok(msg)
        self._log("[ok] " + msg)

    def warn(self, msg: str) -> None:
        ui.warn(msg)
        self._log("[warn] " + msg)

    def err(self, msg: str) -> None:
        ui.err(msg)
        self._log("[err] " + msg)

    def dry(self, msg: str) -> None:
        ui.dry(msg)
        self._log("[dry] " + msg)

    def skip(self, msg: str) -> None:
        ui.skip(msg)
        self._log("[skip] " + msg)

    # ---------- 权限 ----------
    @property
    def is_root(self) -> bool:
        return os.geteuid() == 0

    def need_root(self) -> bool:
        """返回 True 表示已具备 root 权限（直接执行），否则走 sudo。"""
        return self.is_root

    def _sudo(self) -> List[str]:
        if self.is_root:
            return []
        # 非交互环境下加 -n，避免卡在密码提示
        return ["sudo"] if sys.stdin.isatty() else ["sudo", "-n"]

    def confirm(self, question: str, default: bool = False) -> bool:
        if self.yes:
            return True
        # 非交互环境（cron / CI / 管道）下不允许静默按默认值处理高危确认
        if not sys.stdin.isatty():
            ui.err(f"需要交互确认: {question}")
            ui.info("非终端环境下请加 -y 明确表示同意")
            raise SystemExit(3)
        return ui.confirm(question, default=default)

    # ---------- 执行 ----------
    def run(
        self,
        argv: Union[str, Sequence[str]],
        *,
        sudo: bool = False,
        check: bool = False,
        capture: bool = True,
        cwd=None,
        env: Optional[Dict[str, str]] = None,
        timeout: Optional[int] = None,
        quiet: bool = False,
        input_text: Optional[str] = None,
    ) -> Res:
        args: List[str] = shlex.split(argv) if isinstance(argv, str) else [str(a) for a in argv]
        if sudo:
            args = self._sudo() + args
        printable = " ".join(shlex.quote(a) for a in args)

        if self.dry_run:
            if not quiet:
                self.dry(printable)
            self._log("[dry-cmd] " + printable)
            return Res(cmd=printable)

        if self.verbose and not quiet:
            print(ui.dim("  $ " + printable))
        self._log("[cmd] " + printable)

        full_env = dict(os.environ)
        if env:
            full_env.update(env)
        try:
            proc = subprocess.run(
                args,
                cwd=str(cwd or self.workdir or os.getcwd()),
                env=full_env,
                capture_output=capture,
                text=True,
                timeout=timeout,
                input=input_text,
            )
        except FileNotFoundError as exc:
            res = Res(cmd=printable, code=127, err=str(exc))
        except subprocess.TimeoutExpired:
            res = Res(cmd=printable, code=124, err=f"超时 {timeout}s")
        else:
            res = Res(cmd=printable, code=proc.returncode,
                      out=proc.stdout or "", err=proc.stderr or "")

        self._log(f"[rc={res.code}] {printable}" + (f" :: {res.text[:200]}" if res.code else ""))
        if self.verbose and res.text and not quiet:
            for line in res.text.splitlines()[:15]:
                print(ui.dim("    " + line))
        if check and not res.ok:
            raise CommandFailed(printable, res.code, res.out, res.err)
        return res

    def sh(self, script: str, **kw) -> Res:
        """bash -lc 执行一段脚本。"""
        kw.setdefault("capture", True)
        args = ["/bin/bash", "-lc", script]
        if kw.pop("sudo", False):
            args = self._sudo() + args
        if self.dry_run:
            self.dry(script.strip().replace("\n", " ; ")[:200])
            self._log("[dry-sh] " + script.strip()[:400])
            return Res(cmd=script)
        return self.run(args, **kw)

    def out(self, cmd: Union[str, Sequence[str]], **kw) -> str:
        return self.run(cmd, **kw).out.strip()

    def has(self, binary: str) -> bool:
        from shutil import which

        return which(binary) is not None

    def ok_cmd(self, cmd: Union[str, Sequence[str]], **kw) -> bool:
        """静默试探：命令是否成功（用于状态判断，不打印）。"""
        if self.dry_run:
            return False
        return self.run(cmd, capture=True, quiet=True, **kw).ok

    # ---------- 文件 ----------
    @staticmethod
    def _writable(p: Path) -> bool:
        return os.access(str(p), os.W_OK) if p.exists() else os.access(str(p.parent), os.W_OK)

    def write_text(
        self,
        path: Union[str, Path],
        content: str,
        *,
        mode: Optional[str] = None,
        sudo: bool = False,
        backup: bool = False,
    ) -> bool:
        p = Path(path)
        old = ""
        if p.exists():
            try:
                old = p.read_text(encoding="utf-8", errors="replace")
            except OSError:
                old = ""
            if old == content:
                self.skip(f"未变更 {p}")
                return False

        need_sudo = sudo or not self._writable(p)
        if self.dry_run:
            self.dry(f"写 {p}" + ("  (sudo)" if need_sudo else ""))
            return True

        if backup and p.exists():
            ts = _dt.datetime.now().strftime("%Y%m%d%H%M%S")
            self.run(["cp", "-a", str(p), f"{p}.bak.{ts}"], sudo=need_sudo)

        if need_sudo:
            argv = self._sudo() + ["tee", str(p)]
            with subprocess.Popen(argv, stdin=subprocess.PIPE, stdout=subprocess.DEVNULL) as proc:
                proc.communicate(content.encode())
        else:
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(content, encoding="utf-8")

        if mode:
            self.run(["chmod", mode, str(p)], sudo=need_sudo)
        self.ok(f"写入 {p}")
        self._log(f"[write] {p}")
        return True

    def ensure_line(self, path, line: str, *, marker: Optional[str] = None, sudo=False) -> bool:
        p = Path(path)
        marker = marker or line
        try:
            cur = p.read_text(encoding="utf-8", errors="replace") if p.exists() else ""
        except OSError:
            cur = ""
        if marker in cur:
            self.skip(f"{p} 已包含 {marker.strip()[:40]}")
            return False
        new = cur + ("" if not cur or cur.endswith("\n") else "\n") + line + "\n"
        return self.write_text(p, new, sudo=sudo)

    # ---------- 常用状态判断 ----------
    def pkg_installed(self, name: str) -> bool:
        if self.dry_run:
            return False
        return self.run(["dpkg", "-s", name], capture=True, quiet=True).ok

    def ensure_pkg(self, *names: str) -> None:
        missing = [n for n in names if not self.pkg_installed(n)]
        if not missing:
            self.skip(f"已安装 {', '.join(names)}")
            return
        self.run(["apt-get", "install", "-y", *missing], sudo=True, check=False)
        self.ok(f"安装 {', '.join(missing)}")

    def svc_active(self, name: str) -> bool:
        return self.ok_cmd(["systemctl", "is-active", "--quiet", name])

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
