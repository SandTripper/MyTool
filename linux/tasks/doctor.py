"""环境自检：先把「我在哪台机上」说清楚，再动手改任何东西。"""

from __future__ import annotations

import os
import shutil

from linux import ui
from linux.profile import get as get_profile
from linux.registry import task


@task("doctor", desc="环境自检：发行版 / systemd / 容器 / sudo / 关键命令", danger="safe")
def doctor(ctx, o) -> int:
    p = ctx.profile
    ui.section("系统")
    ui.table(["项目", "值"], [
        ["发行版", p.distro_name or "unknown"],
        ["版本", p.version or "-"],
        ["代号", p.codename or "-"],
        ["内核", p.kernel],
        ["架构", p.arch],
        ["用户", f"{os.environ.get('USER', '?')} (uid={os.geteuid()})"],
        ["WSL", "是" if p.is_wsl else "否"],
        ["容器", "是" if p.is_container else "否"],
        ["systemd", "是" if p.has_systemd else "否"],
        ["包管理器", "apt" if p.has_apt else ("dnf" if p.has_dnf else "未知")],
    ])

    ui.section("关键命令")
    tools = ["apt-get", "systemctl", "journalctl", "ufw", "docker", "git", "curl", "ss", "sudo"]
    ui.table(["命令", "路径"], [[t, shutil.which(t) or ui.red("缺失")] for t in tools])

    ui.section("sudo")
    if p.is_root:
        ui.ok("当前是 root，全部命令可直接执行")
    elif ctx.ok_cmd(["sudo", "-n", "true"]):
        ui.ok("sudo 免密可用")
    elif shutil.which("sudo"):
        ui.warn("sudo 需要密码，交互执行时会提示")
    else:
        ui.err("没有 sudo，需要 root 才能做的操作会失败")

    ui.section("init 前置条件")
    problems = []
    if not p.has_apt:
        problems.append("没有 apt-get，init 只支持 Debian/Ubuntu 系")
    if not p.has_systemd:
        problems.append("没有 systemd（容器内常见），service 组不可用")
    if p.is_container:
        problems.append("运行在容器内，部分内核参数/防火墙设置会被跳过")
    if problems:
        for msg in problems:
            ui.warn(msg)
    else:
        ui.ok("可以执行 init / service 全流程")

    ctx.record("doctor", {"profile": p.as_dict(), "problems": problems})
    return 0
