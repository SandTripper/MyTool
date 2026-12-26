"""安全基线：审计、fail2ban、SSH 密钥。"""

from __future__ import annotations

import os

from linux import ui
from linux.registry import Param, task


@task("sec.audit", desc="安全基线检查（只读，不改配置）")
def audit(ctx, o) -> int:
    rows = []

    def add(item, level, msg):
        rows.append([item, level, msg])

    # SSH
    if ctx.has("sshd"):
        conf = ctx.out(["sshd", "-T"]) if not ctx.dry_run else ""
        add("SSH 密码登录", "warn" if "passwordauthentication yes" in conf.lower() else "ok",
            "已禁用" if "passwordauthentication no" in conf.lower() else "未确认/仍开启")
        add("SSH root 登录", "warn" if "permitrootlogin yes" in conf.lower() else "ok", "见 sshd -T")
    else:
        add("SSH", "info", "未安装 openssh-server")

    if ctx.has("ufw"):
        st = ctx.out(["ufw", "status"]) if not ctx.dry_run else ""
        add("防火墙", "ok" if "Status: active" in st else "warn", st.splitlines()[0] if st else "未启用")
    else:
        add("防火墙", "warn", "ufw 未安装")

    if not ctx.dry_run:
        upg = ctx.out(["apt-get", "-s", "upgrade"]) or ""
        cnt = upg.count("^Inst")
        add("待更新包", "warn" if cnt else "ok", f"{cnt} 个")

    add("自动安全更新", "ok" if ctx.has("unattended-upgrade") else "warn",
        "已安装" if ctx.has("unattended-upgrade") else "未安装 unattended-upgrades")

    ui.table(["检查项", "结果", "说明"], rows)
    bad = [r for r in rows if r[1] in ("warn", "high")]
    print()
    if bad:
        ui.warn(f"{len(bad)} 项需要关注")
    else:
        ui.ok("基线检查通过")
    return 0


@task("sec.fail2ban", desc="安装并配置 fail2ban 保护 SSH",
      params=[Param("port", kind="int", default=22, help="SSH 端口"),
              Param("maxretry", kind="int", default=5, help="失败次数"),
              Param("bantime", default="1h", help="封禁时长")],
      needs_root=True, danger="caution")
def fail2ban(ctx, o) -> int:
    ctx.ensure_pkg("fail2ban")
    conf = (
        "[sshd]\nenabled = true\n"
        f"port = {o['port']}\n"
        f"maxretry = {o['maxretry']}\n"
        f"bantime = {o['bantime']}\n"
        "findtime = 10m\n"
    )
    ctx.write_text("/etc/fail2ban/jail.d/mytool-sshd.local", conf, sudo=True)
    ctx.run(["systemctl", "enable", "--now", "fail2ban"], sudo=True, check=True)
    ctx.run(["systemctl", "restart", "fail2ban"], sudo=True)
    if not ctx.dry_run:
        ctx.run(["fail2ban-client", "status", "sshd"], capture=False)
    return 0


@task("sec.sshkey", desc="生成 SSH 密钥并打印公钥",
      params=[Param("email", default="", help="注释"),
              Param("type", default="ed25519", choices=("ed25519", "rsa"), help="密钥类型"),
              Param("file", default="~/.ssh/id_ed25519", help="私钥路径")])
def sshkey(ctx, o) -> int:
    path = os.path.expanduser(o["file"])
    if os.path.exists(path):
        ui.skip(f"{path} 已存在")
    else:
        ctx.run(["ssh-keygen", "-t", o["type"], "-C", o["email"] or os.environ.get("USER", "user"),
                 "-f", path, "-N", ""], check=True)
    if not ctx.dry_run and os.path.exists(path + ".pub"):
        with open(path + ".pub", "r", encoding="utf-8") as fh:
            ui.section("公钥")
            print(fh.read().strip())
    return 0
