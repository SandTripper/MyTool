"""systemd 服务：创建、查看、日志、启停、删除、定时器。"""

from __future__ import annotations

from pathlib import Path

from linux import ui
from linux.registry import Param, task

UNIT_DIR = "/etc/systemd/system"


def _unit_text(o: dict) -> str:
    name = o["name"]
    lines = ["[Unit]"]
    lines.append(f"Description={o['description'] or name}")
    after = "network-online.target"
    if o["after"]:
        after += " " + o["after"]
    lines.append(f"After={after}")
    lines.append("Wants=network-online.target")
    lines.append("")
    lines.append("[Service]")
    lines.append(f"Type={o['type'] or 'simple'}")
    lines.append(f"ExecStart={o['exec']}")
    if o["workdir"]:
        lines.append(f"WorkingDirectory={o['workdir']}")
    if o["user"]:
        lines.append(f"User={o['user']}")
    if o["group"]:
        lines.append(f"Group={o['group']}")
    if o["env"]:
        for pair in o["env"].split(","):
            if pair.strip():
                lines.append(f"Environment={pair.strip()}")
    lines.append(f"Restart={o['restart'] or 'always'}")
    lines.append("RestartSec=5")
    lines.append("StandardOutput=journal")
    lines.append("StandardError=journal")
    lines.append("")
    lines.append("[Install]")
    lines.append(f"WantedBy={o['wanted_by'] or 'multi-user.target'}")
    return "\n".join(lines) + "\n"


@task("service.create", desc="创建 systemd 服务并（可选）立即启动",
      params=[
          Param("name", required=True, help="服务名，如 myapp"),
          Param("exec", required=True, help="启动命令，如 /usr/bin/python3 /opt/app/main.py"),
          Param("description", default="", help="服务描述"),
          Param("user", default="", help="运行用户"),
          Param("group", default="", help="运行用户组"),
          Param("workdir", default="", help="工作目录"),
          Param("restart", default="always", help="Restart 策略"),
          Param("type", default="simple", help="Type: simple/forking/oneshot"),
          Param("after", default="", help="额外 After 依赖"),
          Param("wanted_by", default="multi-user.target", help="WantedBy"),
          Param("env", default="", help="环境变量 KEY=VAL，逗号分隔"),
          Param("enable", kind="bool", help="enable 并立即 start"),
      ],
      needs_root=True, danger="caution",
      examples=["mytool service create --name demo --exec '/usr/bin/sleep 600' --enable --apply"])
def create(ctx, o) -> int:
    if not ctx.profile.has_systemd:
        ui.err("当前系统没有 systemd，无法创建服务")
        return 1
    name = o["name"]
    path = Path(UNIT_DIR) / f"{name}.service"
    ui.info(f"目标单元: {path}")

    ctx.write_text(path, _unit_text(o), mode="644", sudo=True)
    ctx.run(["systemctl", "daemon-reload"], sudo=True, check=True)

    if o["enable"]:
        ctx.run(["systemctl", "enable", "--now", name], sudo=True, check=True)
        ui.ok(f"{name} 已 enable 并启动")
    else:
        ui.info(f"未启用，手动启动: systemctl enable --now {name}")

    if not ctx.dry_run:
        st = ctx.out(["systemctl", "is-active", name]) or "inactive"
        ui.info(f"当前状态: {st}")
    return 0


@task("service.ls", desc="列出所有已加载服务及状态")
def ls(ctx, o) -> int:
    res = ctx.run(["systemctl", "list-units", "--type=service", "--all", "--no-pager",
                   "--no-legend"], capture=True)
    rows = []
    for line in res.out.splitlines():
        parts = line.split()
        if len(parts) >= 4:
            rows.append([parts[0].replace(".service", ""), parts[2], parts[3]])
    ui.table(["服务", "LOAD", "ACTIVE"], rows[:60])
    return 0


@task("service.status", desc="查看服务详细状态",
      params=[Param("name", required=True, help="服务名")])
def status(ctx, o) -> int:
    ctx.run(["systemctl", "status", o["name"], "--no-pager", "-l"], capture=False)
    return 0


@task("service.logs", desc="查看服务日志",
      params=[Param("name", required=True, help="服务名"),
              Param("lines", kind="int", default=50, help="行数"),
              Param("follow", kind="bool", help="持续跟踪")],
      examples=["mytool service logs --name nginx --lines 100"])
def logs(ctx, o) -> int:
    argv = ["journalctl", "-u", o["name"], "-n", str(o["lines"]), "--no-pager"]
    if o["follow"]:
        argv.append("-f")
    ctx.run(argv, capture=False)
    return 0


@task("service.restart", desc="重启服务",
      params=[Param("name", required=True, help="服务名")], needs_root=True)
def restart(ctx, o) -> int:
    ctx.run(["systemctl", "restart", o["name"]], sudo=True, check=True)
    ui.ok(f"{o['name']} restarted")
    return 0


@task("service.rm", desc="停止、禁用并删除服务",
      params=[Param("name", required=True, help="服务名")],
      needs_root=True, danger="high",
      examples=["mytool service rm --name demo --apply"])
def rm(ctx, o) -> int:
    name = o["name"]
    path = Path(UNIT_DIR) / f"{name}.service"
    if not ctx.dry_run and not path.exists():
        ui.warn(f"{path} 不存在，仍然执行 stop/disable")
    if not ctx.confirm(f"确认删除服务 {name}？"):
        ui.skip("已取消")
        return 0
    ctx.run(["systemctl", "stop", name], sudo=True)
    ctx.run(["systemctl", "disable", name], sudo=True)
    ctx.run(["rm", "-f", str(path)], sudo=True)
    ctx.run(["systemctl", "daemon-reload"], sudo=True, check=True)
    ctx.run(["systemctl", "reset-failed", name], sudo=True)
    ui.ok(f"{name} 已删除")
    return 0


@task("service.timer", desc="为已有服务创建 systemd timer",
      params=[Param("name", required=True, help="服务名（同名 timer）"),
              Param("on_calendar", default="daily", help="如 daily / *-*-* 04:00:00 / hourly"),
              Param("exec", default="", help="若服务不存在，用此命令创建 oneshot 服务")],
      needs_root=True, danger="caution")
def timer(ctx, o) -> int:
    name = o["name"]
    svc = Path(UNIT_DIR) / f"{name}.service"
    if not ctx.dry_run and not svc.exists():
        if not o["exec"]:
            ui.err(f"{svc} 不存在，请先 service create 或传 --exec")
            return 1
        ctx.write_text(svc, _unit_text({"name": name, "exec": o["exec"], "description": f"{name} (timer)",
                                        "user": "", "group": "", "workdir": "", "restart": "no",
                                        "type": "oneshot", "after": "", "env": "",
                                        "wanted_by": ""}), mode="644", sudo=True)

    tpl = ("[Unit]\nDescription=Timer for {n}\n\n"
           "[Timer]\nOnCalendar={c}\nPersistent=true\nUnit={n}.service\n\n"
           "[Install]\nWantedBy=timers.target\n").format(n=name, c=o["on_calendar"])
    ctx.write_text(Path(UNIT_DIR) / f"{name}.timer", tpl, mode="644", sudo=True)
    ctx.run(["systemctl", "daemon-reload"], sudo=True, check=True)
    ctx.run(["systemctl", "enable", "--now", f"{name}.timer"], sudo=True, check=True)
    ui.ok(f"{name}.timer 已启用（{o['on_calendar']}）")
    if not ctx.dry_run:
        ctx.run(["systemctl", "list-timers", f"{name}.timer", "--no-pager"], capture=False)
    return 0
