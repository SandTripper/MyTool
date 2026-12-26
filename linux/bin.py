#!/usr/bin/env python3
"""Linux 入口。这个文件是 PyInstaller 的起点，只 import linux.* 。

用法：
    python -m linux.bin doctor
    python -m linux.bin init --apply
    ./mytool-linux service create --name demo --exec "/usr/bin/sleep 100"
"""

from __future__ import annotations

import argparse
import sys
from typing import List, Optional

from linux import registry, ui
from linux.ctx import make_ctx
from linux.profile import get as get_profile

PROG = "mytool"


def _common() -> argparse.ArgumentParser:
    """全局参数。default=SUPPRESS：子解析器不会用默认值覆盖父级已解析的值。"""
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--apply", action="store_true", default=argparse.SUPPRESS,
                        help="兼容旧用法（现在默认就执行）")
    common.add_argument("--dry-run", action="store_true", default=argparse.SUPPRESS,
                        help="只看不干（只打印将执行的命令）")
    common.add_argument("-y", "--yes", action="store_true", default=argparse.SUPPRESS,
                        help="所有确认自动为是")
    common.add_argument("-v", "--verbose", action="store_true", default=argparse.SUPPRESS,
                        help="打印命令输出")
    common.add_argument("--json", action="store_true", default=argparse.SUPPRESS,
                        help="以 JSON 输出结果")
    common.add_argument("-C", "--chdir", default=argparse.SUPPRESS, help="执行前切换目录")
    return common


def _add_params(parser: argparse.ArgumentParser, t) -> None:
    for prm in t.params:
        if prm.kind == "bool":
            parser.add_argument(prm.cli, action="store_true", default=argparse.SUPPRESS,
                                help=prm.help)
            continue
        kw = {"help": prm.help}
        if prm.choices:
            kw["choices"] = prm.choices
        if prm.kind == "int":
            kw["type"] = int
        if prm.required:
            kw["required"] = True
        else:
            kw["default"] = prm.default
        parser.add_argument(prm.cli, **kw)


def _build_parser() -> argparse.ArgumentParser:
    common = _common()
    p = argparse.ArgumentParser(prog=PROG, parents=[common],
                                description="mytool · Linux 工具箱")
    p.add_argument("-V", "--version", action="version", version="mytool linux 0.1.2")
    sub = p.add_subparsers(dest="_group", metavar="<命令组>")

    for gname, tasks in registry.groups().items():
        if len(tasks) == 1:
            # 单任务组：直接在组上挂参数，mytool init --apply 就能用
            t = tasks[0]
            gp = sub.add_parser(gname, parents=[common], help=t.desc, description=t.desc)
            _add_params(gp, t)
            gp.set_defaults(_action=None)
            continue

        gp = sub.add_parser(gname, parents=[common],
                            help="", description=f"{gname} 命令组")
        gsub = gp.add_subparsers(dest="_action", metavar="<动作>")
        for t in tasks:
            sp = gsub.add_parser(t.short, parents=[common], help=t.desc, description=t.desc)
            _add_params(sp, t)
    return p


def _resolve(group: str, action: Optional[str]):
    tasks = registry.groups().get(group, [])
    if not tasks:
        return None
    if action is None:
        return tasks[0] if len(tasks) == 1 else None
    for t in tasks:
        if t.short == action:
            return t
    return None


def cmd_list(args) -> int:
    prof = get_profile()
    ui.banner("mytool · Linux 工具箱", prof.label())
    print()
    for gname, tasks in registry.groups().items():
        print(ui.bold(gname))
        for t in tasks:
            flags = ""
            if t.needs_root:
                flags += " " + ui.yellow("[root]")
            if t.danger == "high":
                flags += " " + ui.red("[危险]")
            print(f"  {t.short:<10} {t.desc}{flags}")
    print()
    print(ui.dim("用法: mytool <命令组> <动作> [选项]  ·  默认直接执行，--dry-run 只看不干"))
    return 0


def main(argv: Optional[List[str]] = None) -> int:
    from linux import tasks as _tasks  # noqa: F401  触发注册

    argv = list(sys.argv[1:] if argv is None else argv)
    if not argv:
        return cmd_list(None)

    parser = _build_parser()
    args = parser.parse_args(argv)

    if getattr(args, "_group", None) is None:
        return cmd_list(args)

    t = _resolve(args._group, getattr(args, "_action", None))
    if t is None:
        # 组存在但动作缺失/不匹配
        ui.err(f"未知命令: {' '.join(x for x in (args._group, getattr(args, '_action', None)) if x)}")
        print(ui.dim("可用命令组: " + ", ".join(registry.groups())))
        return 2

    ctx = make_ctx(
        dry_run=bool(getattr(args, "dry_run", False)),
        yes=getattr(args, "yes", False),
        verbose=getattr(args, "verbose", False),
        workdir=getattr(args, "chdir", None),
    )

    opts = {}
    for prm in t.params:
        key = prm.name
        opts[key] = getattr(args, key.replace("-", "_"), prm.default)

    prof = ctx.profile
    if t.needs_root and not prof.is_root:
        ui.warn("该命令需要 root，执行时会通过 sudo 提权")

    ui.banner(f"mytool {t.name}", prof.label() + ("  ·  dry-run" if ctx.dry_run else "  ·  APPLY"))
    try:
        rc = t.func(ctx, opts)
    except Exception as exc:  # noqa: BLE001
        ui.err(f"{type(exc).__name__}: {exc}")
        ctx._log(f"[exception] {type(exc).__name__}: {exc}")
        return 1

    print()
    if getattr(args, "json", False):
        print(ctx.dump_json())
    else:
        print(ui.dim(f"日志: {ctx.log_path}"))
        if ctx.dry_run:
            print(ui.magenta("dry-run：什么都没改。去掉 --dry-run 即执行"))
    return int(rc or 0)


if __name__ == "__main__":
    raise SystemExit(main())
