"""Ubuntu 新机初始化：直接执行 InitSystem 的 init_ubuntu22.sh。

脚本原本有 11 个交互式 read，这里把每个 y/n 映射成 CLI 参数，
按脚本的询问顺序拼成 stdin 喂进去 —— 行为与手工执行完全一致，
但可以一次指定、可以无人值守、可以 --dry-run 预演。

远程拉取失败时自动回落到打包在二进制里的同一份脚本。
"""

from __future__ import annotations

import hashlib
import os
import shutil
from pathlib import Path

from linux import ui
from linux.registry import Param, task
from linux.resources import read as read_template

SCRIPT_URL = "https://raw.githubusercontent.com/SandTripper/InitSystem/main/ubuntu/init_ubuntu22.sh"
FALLBACK = "init_ubuntu22.sh"


def _cache_path() -> Path:
    base = Path(os.environ.get("XDG_CACHE_HOME", str(Path.home() / ".cache")))
    d = base / "mytool"
    d.mkdir(parents=True, exist_ok=True)
    return d / FALLBACK


def _sha(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()[:16]


def _answers(o: dict) -> list:
    """严格按脚本里 read 的顺序生成答案。"""
    yn = lambda b: "y" if b else "n"  # noqa: E731
    return [
        yn(o["disable_ufw"]),      # 1 停用 ufw
        yn(o["change_dns"]),       # 2 改 DNS
        str(o["swap_mb"]),         # 3 swap 大小（MB，0 跳过）
        yn(o["change_apt"]),       # 4 换 apt 源
        yn(o["change_pip"]),       # 5 换 pip 源
        yn(o["with_mysql"]),       # 6 mysql
        yn(o["with_docker"]),      # 7 docker
        yn(o["with_zsh"]),         # 8 oh-my-zsh
        yn(o["with_speedtest"]),   # 9 speedtest
        yn(o["with_sshkey"]),      # 10 写入内置公钥
        yn(o["with_frp"]),         # 11 frp server
    ]


def _fetch(ctx, url: str, offline: bool):
    """返回 (脚本文本, 来源说明)。"""
    cache = _cache_path()

    if ctx.dry_run and not cache.exists():
        ui.info("dry-run 不联网，展示内置副本（与线上版本可能略有差异）")
        return read_template(FALLBACK), "builtin(dry-run)"

    if not offline:
        ui.info(f"拉取 {url}")
        res = ctx.run(["curl", "-fsSL", "--max-time", "30", url, "-o", str(cache)],
                      timeout=45, quiet=True)
        if res.ok and cache.exists():
            text = cache.read_text(encoding="utf-8")
            ui.ok(f"已下载 {len(text.splitlines())} 行 → {cache}")
            return text, f"remote:{url}"

    # 拉取失败/--offline 一律用随二进制打包的内置副本，避免用到上一次残留的旧缓存
    if cache.exists() and _sha(cache.read_text(encoding="utf-8")) != _sha(read_template(FALLBACK)):
        ui.warn("拉取失败：本地缓存与内置副本不一致，忽略缓存，使用内置副本")
    else:
        ui.warn("拉取失败，使用内置副本")
    return read_template(FALLBACK), "builtin"


@task("init", desc="Ubuntu 22.04/24.04 新机初始化（执行 InitSystem/init_ubuntu22.sh，参数化交互）",
      params=[
          Param("disable_ufw", kind="bool", help="停用 ufw 防火墙"),
          Param("change_dns", kind="bool", help="改 DNS 为 119.29.29.29 等"),
          Param("swap_mb", kind="int", default=0, help="swap 大小 MB，0 跳过"),
          Param("change_apt", kind="bool", help="apt 换阿里云源"),
          Param("change_pip", kind="bool", help="pip 换阿里云源"),
          Param("with_mysql", kind="bool", help="安装 mysql-server"),
          Param("with_docker", kind="bool", help="安装 docker-ce + 国内加速"),
          Param("with_zsh", kind="bool", help="oh-my-zsh + powerlevel10k"),
          Param("with_speedtest", kind="bool", help="安装 speedtest"),
          Param("with_sshkey", kind="bool", help="写入脚本内置的 SSH 公钥"),
          Param("with_frp", kind="bool", help="安装 frps 服务端"),
          Param("interactive", kind="bool", help="不喂答案，让脚本自己问"),
          Param("offline", kind="bool", help="不联网，直接用内置脚本"),
          Param("show", kind="bool", help="只打印脚本内容和将要输入的答案"),
          Param("script", default=SCRIPT_URL, help="脚本地址"),
      ],
      needs_root=True, danger="caution",
      examples=[
          "mytool init --dry-run",
          "mytool init --change-apt --change-pip --swap-mb 2048 --with-docker",
          "mytool init --with-mysql --with-zsh --with-frp -y",
          "mytool init --interactive",
      ])
def init(ctx, o) -> int:
    if not ctx.profile.has_apt:
        ui.err("该脚本只适用于 Debian/Ubuntu 系")
        return 1

    prof = ctx.profile
    if prof.distro_id != "ubuntu" or prof.codename not in ("jammy", "noble"):
        ui.err(f"init 脚本只支持 Ubuntu 22.04 (jammy) / 24.04 (noble)，"
               f"当前: {prof.distro_name or 'unknown'}（{prof.codename or '?'}）")
        return 1

    text, source = _fetch(ctx, o["script"], o["offline"])
    answers = _answers(o)

    ui.section("脚本")
    ui.table(["项目", "值"], [
        ["来源", source],
        ["行数", str(len(text.splitlines()))],
        ["sha256", _sha(text)],
        ["内置副本", _sha(read_template(FALLBACK))],
    ])
    if _sha(text) != _sha(read_template(FALLBACK)):
        ui.warn("远程脚本与内置副本不一致（上游有更新），本次使用远程版本")

    ui.section("将要输入的回答")
    order = ["停用 ufw", "改 DNS", "swap(MB)", "换 apt 源", "换 pip 源",
             "mysql", "docker", "oh-my-zsh", "speedtest", "内置公钥", "frp"]
    ui.table(["#", "脚本问题", "回答"], [[str(i), q, a] for i, (q, a) in enumerate(zip(order, answers), 1)])

    if o["show"]:
        ui.section("脚本内容")
        print(text)
        return 0

    if ctx.dry_run:
        ui.section("将执行")
        ui.dry("sudo bash <script>    （stdin 喂入上面 11 行答案）")
        ui.info("dry-run 结束，去掉 --dry-run 即执行")
        return 0

    # 落盘一份到临时目录，避免 curl 直管
    run_path = _cache_path()
    run_path.write_text(text, encoding="utf-8")

    if not ctx.is_root:
        ui.info("预取 sudo 凭证（避免密码输入与脚本 stdin 打架）")
        if not ctx.run(["sudo", "-v"], capture=False).ok:
            ui.err("sudo 认证失败")
            return 1

    stdin_text = None if o["interactive"] else "\n".join(answers) + "\n"
    ui.section("执行")
    ui.info(f"{'交互模式' if o['interactive'] else '自动回答'} · 预计 5-30 分钟，过程直接输出到终端")

    argv = ([] if ctx.is_root else ["sudo", "-n"]) + ["bash", str(run_path)]
    res = ctx.run(argv, capture=False, input_text=stdin_text,
                  env={"DEBIAN_FRONTEND": "noninteractive"}, timeout=7200)

    print()
    if res.ok:
        ui.ok("初始化脚本执行完成")
        ctx.record("init", {"source": source, "answers": answers, "rc": 0})
        ui.info("建议重登录一次让 shell / 组权限生效")
        return 0

    ui.err(f"脚本退出码 {res.code}，检查上面的输出定位失败步骤")
    ctx.record("init", {"source": source, "answers": answers, "rc": res.code})
    return 1
