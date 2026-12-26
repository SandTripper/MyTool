"""网络与防火墙：网卡、端口、ufw、代理。"""

from __future__ import annotations

import os

from linux import ui
from linux.registry import Param, task


@task("net.info", desc="网卡、IP、路由、DNS 一览")
def info(ctx, o) -> int:
    res = ctx.run(["ip", "-br", "-4", "addr"], capture=True)
    rows = [[p[0], p[2] if len(p) > 2 else "-"] for p in
            (line.split() for line in res.out.splitlines()) if p]
    ui.section("地址")
    ui.table(["接口", "IPv4"], rows)

    ui.section("默认路由")
    ctx.run(["ip", "route", "show", "default"], capture=False)

    ui.section("DNS")
    ctx.run(["cat", "/etc/resolv.conf"], capture=False)
    return 0


@task("net.ports", desc="列出监听端口及对应进程",
      params=[Param("grep", default="", help="只显示匹配的端口/进程")])
def ports(ctx, o) -> int:
    res = ctx.run(["ss", "-tulnp"], capture=True)
    rows = []
    for line in res.out.splitlines()[1:]:
        parts = line.split()
        if len(parts) >= 5:
            proc = " ".join(parts[5:]) if len(parts) > 5 else "-"
            rows.append([parts[0], parts[4], proc[:60]])
    if o["grep"]:
        rows = [r for r in rows if o["grep"] in " ".join(r)]
    ui.table(["类型", "本地地址", "进程"], rows)
    return 0


@task("net.ufw", desc="配置 ufw：默认拒绝入站、仅放行指定端口",
      params=[Param("allow", default="22/tcp", help="放行规则，逗号分隔"),
              Param("disable", kind="bool", help="关闭并禁用 ufw")],
      needs_root=True, danger="high",
      examples=["mytool net ufw --allow 22/tcp,80/tcp,443/tcp --apply"])
def ufw(ctx, o) -> int:
    if not ctx.has("ufw"):
        ctx.ensure_pkg("ufw")
    if o["disable"]:
        if not ctx.confirm("确认关闭防火墙？"):
            return 0
        ctx.run(["ufw", "disable"], sudo=True)
        return 0
    ctx.run(["ufw", "default", "deny", "incoming"], sudo=True)
    ctx.run(["ufw", "default", "allow", "outgoing"], sudo=True)
    for rule in o["allow"].split(","):
        if rule.strip():
            ctx.run(["ufw", "allow", rule.strip()], sudo=True)
    ctx.run(["ufw", "--force", "enable"], sudo=True)
    if not ctx.dry_run:
        ctx.run(["ufw", "status", "numbered"], capture=False)
    return 0


@task("net.proxy", desc="设置/清除当前 shell 的代理环境变量文件",
      params=[Param("url", default="http://127.0.0.1:7890", help="代理地址"),
              Param("unset", kind="bool", help="清除代理")])
def proxy(ctx, o) -> int:
    target = os.path.expanduser("~/.mytool-proxy.sh")
    if o["unset"]:
        ctx.write_text(target, "# 代理已清除\n")
        ui.ok(f"已清空 {target}（重新 source 后生效）")
        return 0
    body = (
        f'export http_proxy="{o["url"]}"\n'
        f'export https_proxy="{o["url"]}"\n'
        f'export all_proxy="{o["url"]}"\n'
        f'export no_proxy="localhost,127.0.0.1,::1"\n'
    )
    ctx.write_text(target, body)
    ui.ok(f"写入 {target}，执行 source {target} 生效")
    return 0
