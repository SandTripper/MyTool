"""apt 相关：换源、装包、清理、锁版本。"""

from __future__ import annotations

from linux import ui
from linux.registry import Param, task

MIRRORS = {
    "tsinghua": {
        "ubuntu": "https://mirrors.tuna.tsinghua.edu.cn/ubuntu",
        "debian": "https://mirrors.tuna.tsinghua.edu.cn/debian",
    },
    "aliyun": {
        "ubuntu": "https://mirrors.aliyun.com/ubuntu",
        "debian": "https://mirrors.aliyun.com/debian",
    },
    "ustc": {
        "ubuntu": "https://mirrors.ustc.edu.cn/ubuntu",
        "debian": "https://mirrors.ustc.edu.cn/debian",
    },
}

BASE_LIST = """# 由 mytool 生成 · {mirror}
deb {host}/ {codename} main restricted universe multiverse
deb {host}/ {codename}-updates main restricted universe multiverse
deb {host}/ {codename}-backports main restricted universe multiverse
deb {host}/ {codename}-security main restricted universe multiverse
"""

DEB822 = """# 由 mytool 生成 · {mirror}
Types: deb
URIs: {host}/
Suites: {codename} {codename}-updates {codename}-backports {codename}-security
Components: main restricted universe multiverse
Signed-By: /usr/share/keyrings/ubuntu-archive-keyring.gpg
"""


@task("pkg.mirror", desc="替换 apt 源为国内镜像",
      params=[Param("mirror", default="tsinghua", choices=tuple(MIRRORS), help="镜像站")],
      needs_root=True, danger="caution", examples=["mytool pkg mirror --mirror aliyun --apply"])
def mirror(ctx, o) -> int:
    host = MIRRORS[o["mirror"]]["ubuntu"]
    codename = ctx.profile.codename or "jammy"
    if not ctx.profile.has_apt:
        ui.err("不是 Debian/Ubuntu 系，跳过")
        return 1

    deb822 = "/etc/apt/sources.list.d/ubuntu.sources"
    legacy = "/etc/apt/sources.list"

    if ctx.dry_run:
        ui.info(f"目标镜像: {host}  代号: {codename}")
        ui.info(f"将写入 {deb822 if ctx.has('apt') else legacy}（含备份）")
        return 0

    if __import__("os").path.exists(deb822):
        ctx.write_text(deb822, DEB822.format(mirror=o["mirror"], host=host, codename=codename),
                       sudo=True, backup=True)
        ctx.write_text(legacy, f"# 已由 mytool 迁移到 {deb822}\n", sudo=True, backup=True)
    else:
        ctx.write_text(legacy, BASE_LIST.format(mirror=o["mirror"], host=host, codename=codename),
                       sudo=True, backup=True)

    ctx.run(["apt-get", "update"], sudo=True)
    ui.ok(f"apt 源已切换到 {o['mirror']}")
    return 0


@task("pkg.install", desc="安装软件包（幂等，已装的跳过）",
      params=[Param("packages", required=True, help="包名，逗号分隔")],
      needs_root=True, examples=["mytool pkg install --packages htop,tmux --apply"])
def install(ctx, o) -> int:
    names = [x.strip() for x in o["packages"].split(",") if x.strip()]
    if not names:
        ui.err("没有包名")
        return 1
    missing = [n for n in names if not ctx.pkg_installed(n)]
    if not missing:
        ui.ok("全部已安装")
        return 0
    ui.info(f"待安装 {len(missing)}: {', '.join(missing)}")
    ctx.run(["apt-get", "install", "-y", *missing], sudo=True, check=True)
    ui.ok("完成")
    return 0


@task("pkg.clean", desc="清理 apt 缓存、无用依赖、旧内核",
      params=[Param("deep", kind="bool", help="同时删除不再需要的依赖")],
      needs_root=True, danger="caution")
def clean(ctx, o) -> int:
    ctx.run(["apt-get", "autoclean"], sudo=True)
    if o["deep"]:
        if not ctx.confirm("将执行 autoremove，可能移除你手动装的依赖，继续？"):
            ui.skip("已取消")
            return 0
        ctx.run(["apt-get", "autoremove", "-y"], sudo=True)
    ctx.run(["apt-get", "clean"], sudo=True)
    ui.ok("清理完成")
    return 0


@task("pkg.hold", desc="锁定/解锁软件包版本",
      params=[Param("packages", required=True, help="包名，逗号分隔"),
              Param("unhold", kind="bool", help="解除锁定")],
      needs_root=True, danger="caution")
def hold(ctx, o) -> int:
    names = [x.strip() for x in o["packages"].split(",") if x.strip()]
    verb = "unhold" if o["unhold"] else "hold"
    ctx.run(["apt-mark", verb, *names], sudo=True, check=True)
    ui.ok(f"{verb}: {', '.join(names)}")
    return 0
