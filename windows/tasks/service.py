"""Windows 服务：用 sc.exe 创建、查询、删除。"""

from __future__ import annotations

from windows import ui
from windows.registry import Param, task


@task("service.create", desc="创建 Windows 服务（sc.exe create）",
      params=[
          Param("name", required=True, help="服务名"),
          Param("bin", required=True, help="可执行文件完整路径"),
          Param("display", default="", help="显示名称"),
          Param("start", default="auto", choices=("auto", "demand", "disabled"),
                help="启动类型"),
          Param("account", default="LocalSystem", help="运行账户"),
          Param("depends", default="", help="依赖服务，逗号分隔"),
      ],
      needs_root=True, danger="caution",
      examples=['mytool service create --name myapp --bin "C:\\app\\run.exe" --apply'])
def create(ctx, o) -> int:
    if not ctx.require_admin("创建服务需要管理员"):
        return 1
    if ctx.service_exists(o["name"]):
        ui.skip(f"{o['name']} 已存在")
        return 0
    argv = ["sc.exe", "create", o["name"], "start=", o["start"],
            "binPath=", o["bin"], "obj=", o["account"]]
    if o["display"]:
        argv += ["DisplayName=", o["display"]]
    if o["depends"]:
        argv += ["depend=", o["depends"]]
    ctx.run(argv, check=True, timeout=60)
    ctx.run(["sc.exe", "description", o["name"], o["display"] or o["name"]], timeout=60)
    ui.ok(f"{o['name']} 已创建（start={o['start']}）")
    ui.info(f"启动: sc.exe start {o['name']}")
    return 0


@task("service.ls", desc="列出服务及状态",
      params=[Param("filter", default="", help="名称过滤")])
def ls(ctx, o) -> int:
    if ctx.dry_run:
        ui.dry("sc.exe query type= service state= all")
        return 0
    res = ctx.run(["sc.exe", "query", "type=", "service", "state=", "all"], timeout=60)
    rows, cur = [], {}
    for line in res.out.splitlines():
        line = line.strip()
        if line.startswith("SERVICE_NAME:"):
            cur = {"name": line.split(":", 1)[1].strip()}
        elif line.startswith("STATE") and cur:
            cur["state"] = line.split(":", 1)[1].strip()
        elif not line and cur.get("name"):
            rows.append([cur["name"], cur.get("state", "-")])
            cur = {}
    if o["filter"]:
        rows = [r for r in rows if o["filter"].lower() in r[0].lower()]
    ui.table(["服务", "状态"], rows[:80])
    return 0


@task("service.restart", desc="重启服务",
      params=[Param("name", required=True, help="服务名")],
      needs_root=True)
def restart(ctx, o) -> int:
    if not ctx.require_admin():
        return 1
    ctx.run(["sc.exe", "stop", o["name"]], timeout=120)
    ctx.run(["sc.exe", "start", o["name"]], check=True, timeout=120)
    ui.ok(f"{o['name']} 已重启")
    return 0


@task("service.rm", desc="停止并删除服务",
      params=[Param("name", required=True, help="服务名")],
      needs_root=True, danger="high")
def rm(ctx, o) -> int:
    if not ctx.require_admin():
        return 1
    if not ctx.confirm(f"确认删除服务 {o['name']}？"):
        return 0
    ctx.run(["sc.exe", "stop", o["name"]], timeout=120)
    ctx.run(["sc.exe", "delete", o["name"]], check=True, timeout=60)
    ui.ok(f"{o['name']} 已删除")
    return 0
