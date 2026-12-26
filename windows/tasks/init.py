"""Windows 新机初始化：长路径、显示扩展名、电源、休眠、时区、winget 批量装。"""

from __future__ import annotations

from typing import Callable, List, Tuple

from windows import ui
from windows.registry import Param, task

NTCURRENT = r"SOFTWARE\Microsoft\Windows NT\CurrentVersion"
EXPLORER = r"SOFTWARE\Microsoft\Windows\CurrentVersion\Explorer\Advanced"
FS = r"SYSTEM\CurrentControlSet\Control\FileSystem"
POWER = r"SYSTEM\CurrentControlSet\Control\Power"


def _s_longpath(ctx, o):
    return ctx.reg_set(FS, "LongPathsEnabled", 1, "dword")


def _s_explorer(ctx, o):
    ctx.reg_set(EXPLORER, "HideFileExt", 0, "dword")
    ctx.reg_set(EXPLORER, "Hidden", 1, "dword")
    ctx.reg_set(EXPLORER, "ShowSuperHidden", 1, "dword")
    ctx.reg_set(EXPLORER, "LaunchTo", 1, "dword")  # 打开「此电脑」
    return True


def _s_power(ctx, o):
    plan = o["power_plan"]
    if plan == "none":
        ui.skip("--power-plan none")
        return False
    if ctx.dry_run:
        ui.dry(f"powercfg /setactive {plan}")
        return True
    ctx.run(["powercfg", "/setactive", plan], timeout=30)
    return True


def _s_hibernate(ctx, o):
    if not o["no_hibernate"]:
        ui.skip("保留休眠")
        return False
    ctx.run(["powercfg", "/hibernate", "off"], timeout=30)
    return True


def _s_timezone(ctx, o):
    ctx.run(["tzutil", "/s", o["timezone"]], timeout=30)
    return True


def _s_devmode(ctx, o):
    if not o["dev_mode"]:
        ui.skip("未指定 --dev-mode")
        return False
    return ctx.reg_set(NTCURRENT, "AllowDevelopmentWithoutDevLicense", 1, "dword")


def _s_winget(ctx, o):
    apps = [a.strip() for a in (o["winget_apps"] or "").split(",") if a.strip()]
    if not apps:
        ui.skip("未指定 --winget-apps")
        return False
    if not ctx.profile.has_winget:
        ui.err("没有 winget，跳过（可从 Microsoft Store 装 App Installer）")
        return False
    for app in apps:
        ctx.run(["winget", "install", "--id", app, "-e", "--accept-package-agreements",
                 "--accept-source-agreements", "--silent"], timeout=900)
    return True


STEPS: List[Tuple[str, str, Callable]] = [
    ("longpath", "启用长路径支持", _s_longpath),
    ("explorer", "显示扩展名 / 隐藏文件", _s_explorer),
    ("power", "电源计划", _s_power),
    ("hibernate", "关闭休眠", _s_hibernate),
    ("timezone", "时区", _s_timezone),
    ("devmode", "开发者模式", _s_devmode),
    ("winget", "批量安装软件", _s_winget),
]


@task("init", desc="Windows 新机初始化（7 步，幂等）",
      params=[
          Param("only", default="", help="只跑指定步骤"),
          Param("skip", default="", help="跳过指定步骤"),
          Param("power_plan", default="8c5e7fda-e8bf-4a96-9a85-a6e23a8c635c",
                help="电源计划 GUID（默认高性能，none 跳过）"),
          Param("no_hibernate", kind="bool", help="关闭休眠释放磁盘"),
          Param("timezone", default="China Standard Time", help="时区 ID（tzutil /l 查看）"),
          Param("dev_mode", kind="bool", help="开启开发者模式"),
          Param("winget_apps", default="", help="winget 包 ID，逗号分隔"),
      ],
      needs_root=True, danger="caution",
      examples=["mytool init --no-hibernate --dev-mode --apply",
                "mytool init --winget-apps Git.Git,Microsoft.VisualStudioCode --apply"],
      steps=tuple(s[0] for s in STEPS))
def init(ctx, o) -> int:
    if not ctx.require_admin("修改注册表和系统设置需要管理员"):
        return 1

    only = {x.strip() for x in o["only"].split(",") if x.strip()}
    skip = {x.strip() for x in o["skip"].split(",") if x.strip()}
    plan = [s for s in STEPS if (not only or s[0] in only) and s[0] not in skip]

    ui.info(f"共 {len(plan)} 步: {', '.join(s[0] for s in plan)}")
    done, failed = [], []
    for i, (name, title, fn) in enumerate(plan, 1):
        ui.step(i, len(plan), f"{name} · {title}")
        try:
            if fn(ctx, o):
                done.append(name)
            else:
                ui.skip(f"{name} 未执行")
        except Exception as exc:  # noqa: BLE001
            ui.err(f"{name} 失败: {exc}")
            failed.append(name)

    print()
    ui.section("汇总")
    ui.table(["已执行", "失败"], [[", ".join(done) or "-", ", ".join(failed) or "-"]])
    ui.info("注册表改动需注销或重启资源管理器后生效")
    ctx.record("init", {"done": done, "failed": failed})
    return 1 if failed else 0
