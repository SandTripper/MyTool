"""Docker：安装与清理。"""

from __future__ import annotations

from linux import ui
from linux.registry import Param, task


@task("docker.install", desc="通过官方源安装 docker-ce",
      needs_root=True, danger="caution")
def install(ctx, o) -> int:
    if ctx.has("docker"):
        ui.skip("docker 已安装: " + ctx.out(["docker", "--version"]))
        return 0
    if not ctx.profile.has_apt:
        ui.err("只实现了 apt 路径")
        return 1
    script = (
        "install -m 0755 -d /etc/apt/keyrings && "
        "curl -fsSL https://download.docker.com/linux/ubuntu/gpg | "
        "gpg --dearmor -o /etc/apt/keyrings/docker.gpg && "
        "chmod a+r /etc/apt/keyrings/docker.gpg && "
        'echo "deb [arch=$(dpkg --print-architecture) signed-by=/etc/apt/keyrings/docker.gpg] '
        'https://download.docker.com/linux/ubuntu $(. /etc/os-release && echo $VERSION_CODENAME) stable" '
        "> /etc/apt/sources.list.d/docker.list && "
        "apt-get update && apt-get install -y docker-ce docker-ce-cli containerd.io "
        "docker-buildx-plugin docker-compose-plugin"
    )
    if ctx.sh(script, sudo=True, timeout=900).ok:
        ctx.run(["systemctl", "enable", "--now", "docker"], sudo=True)
        ui.ok("docker 安装完成")
        return 0
    ui.err("安装失败，检查网络或镜像源")
    return 1


@task("docker.clean", desc="清理停止的容器、无用镜像、构建缓存",
      params=[Param("all_images", kind="bool", help="删除所有未使用镜像")],
      needs_root=True, danger="high")
def clean(ctx, o) -> int:
    if not ctx.confirm("将删除未使用的容器/网络/镜像/缓存，继续？"):
        return 0
    ctx.run(["docker", "container", "prune", "-f"], sudo=True)
    ctx.run(["docker", "image", "prune", "-a" if o["all_images"] else "", "-f"], sudo=True)
    ctx.run(["docker", "volume", "prune", "-f"], sudo=True)
    ctx.run(["docker", "builder", "prune", "-f"], sudo=True)
    if not ctx.dry_run:
        ctx.run(["docker", "system", "df"], capture=False)
    return 0
