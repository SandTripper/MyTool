"""Windows 侧终端输出。Windows Terminal / conhost 都按 UTF-8 走。"""

from __future__ import annotations

import os
import sys

try:  # 老 conhost 默认 GBK，先拧成 UTF-8
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")  # type: ignore[attr-defined]
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")  # type: ignore[attr-defined]
except Exception:
    pass

_NO_COLOR = bool(os.environ.get("NO_COLOR"))
_ANSI = bool(os.environ.get("WT_SESSION")) or bool(os.environ.get("ANSICON")) \
    or os.environ.get("TERM_PROGRAM") == "vscode" or os.environ.get("COLORTERM")


def _tty() -> bool:
    try:
        return sys.stdout.isatty()
    except Exception:
        return False


def _c(text: str, code: str) -> str:
    if _NO_COLOR or not _tty() or not _ANSI:
        return text
    return f"\033[{code}m{text}\033[0m"


def bold(t): return _c(t, "1")


def dim(t): return _c(t, "2")


def green(t): return _c(t, "32")


def yellow(t): return _c(t, "33")


def red(t): return _c(t, "31")


def cyan(t): return _c(t, "36")


def magenta(t): return _c(t, "35")


def banner(title: str, subtitle: str = "") -> None:
    print(bold(title))
    if subtitle:
        print(dim("  " + subtitle))


def section(title: str) -> None:
    print()
    print(cyan("| ") + bold(title))


def step(index: int, total: int, title: str) -> None:
    print(f"{dim(f'[{index}/{total}]'.rjust(7))} {bold(title)}")


def ok(msg: str) -> None:
    print(f"  {green('[+]')} {msg}")


def skip(msg: str) -> None:
    print(f"  {dim('[-]')} {dim(msg)}")


def warn(msg: str) -> None:
    print(f"  {yellow('[!]')} {msg}")


def err(msg: str) -> None:
    print(f"  {red('[x]')} {msg}")


def info(msg: str) -> None:
    print(f"  {cyan('[>]')} {msg}")


def dry(msg: str) -> None:
    print(f"  {magenta('[dry]')} {dim(msg)}")


def table(headers, rows, max_width: int = 46) -> None:
    rows = [[str(c) for c in r] for r in rows]
    widths = [len(h) for h in headers]
    for r in rows:
        for i, cell in enumerate(r):
            if i < len(widths):
                widths[i] = max(widths[i], len(cell))
    widths = [min(w, max_width) for w in widths]

    def fmt(cells):
        out = []
        for i, cell in enumerate(cells):
            w = widths[i] if i < len(widths) else len(cell)
            cell = cell if len(cell) <= w else cell[: max(0, w - 1)] + "…"
            out.append(cell.ljust(w))
        return "  ".join(out).rstrip()

    print(bold(fmt(headers)))
    print(dim("  ".join("-" * w for w in widths)))
    for r in rows:
        print(fmt(r))


def confirm(question: str, default: bool = False) -> bool:
    if not _tty():
        return default
    try:
        raw = input(bold(question) + (" [Y/n]: " if default else " [y/N]: ")).strip().lower()
    except (EOFError, KeyboardInterrupt):
        print()
        return default
    if not raw:
        return default
    return raw in ("y", "yes", "是")


def choose(title: str, options, default: int = 1) -> int:
    if not options or not _tty():
        return default
    print()
    print(bold(title))
    for i, opt in enumerate(options, 1):
        print(f"  {dim(str(i).rjust(2))}) {opt}")
    while True:
        try:
            raw = input(f"选择 [{default}]: ").strip()
        except (EOFError, KeyboardInterrupt):
            print()
            return default
        if not raw:
            return default
        if raw.isdigit() and 1 <= int(raw) <= len(options):
            return int(raw)
        print(red("  无效输入"))
