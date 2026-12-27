"""WireGuard：安装、服务端初始化、状态查看、加客户端。

（命令组名 wireguard，对应常见的 VPN 工具 WireGuard。）
"""

from __future__ import annotations

import ipaddress
import re
import sys

from linux import ui
from linux.registry import Param, task

CONF_DIR = "/etc/wireguard"
CONF_FILE = "/etc/wireguard/wg0.conf"
CLIENT_DIR = "/etc/wireguard/clients"
META_FILE = "/etc/wireguard/mytool.env"
SYSCTL_FILE = "/etc/sysctl.d/99-wireguard.conf"


def _keypair(ctx):
    """返回 (私钥, 公钥)；dry-run 时返回占位符。"""
    if ctx.dry_run:
        return "<private-key>", "<public-key>"
    priv = ctx.out(["wg", "genkey"], quiet=True)
    pub = ctx.out(["wg", "pubkey"], input_text=priv + "\n", quiet=True)
    if not priv or not pub:
        raise RuntimeError("wg genkey / wg pubkey 失败，确认已安装 wireguard-tools")
    return priv, pub


def _egress(ctx) -> str:
    """默认出口网卡名（用于 MASQUERADE）。"""
    if ctx.dry_run:
        return "eth0"
    res = ctx.run(["/bin/bash", "-c", "ip route show default 2>/dev/null | awk '{print $5; exit}'"],
                  quiet=True)
    return (res.out or "").strip() or "eth0"


def _read(ctx, path: str) -> str:
    if ctx.dry_run:
        return ""
    return ctx.run(["cat", path], sudo=True, quiet=True).out


def _parse_meta(text: str) -> dict:
    meta = {"ENDPOINT": "<endpoint>", "PORT": "51820", "ADDRESS": "10.0.0.1/24",
            "NETWORK": "10.0.0.0/24", "DNS": "223.5.5.5, 114.114.114.114",
            "SERVER_PUBKEY": "<server-pubkey>"}
    for line in text.splitlines():
        if "=" in line:
            k, v = line.split("=", 1)
            meta[k.strip()] = v.strip()
    return meta


@task("wireguard.install",
      desc="安装 WireGuard；给 --endpoint 时生成服务端 wg0.conf 并开机自启",
      params=[
          Param("endpoint", default="", help="公网 IP 或域名；留空只装软件不写配置"),
          Param("port", kind="int", default=51820, help="监听端口（UDP）"),
          Param("address", default="10.0.0.1/24", help="服务端隧道地址（与 InitSystem 的 add_wg_client.sh 一致）"),
          Param("dns", default="223.5.5.5, 114.114.114.114", help="下发给客户端的 DNS"),
      ],
      needs_root=True, danger="caution",
      examples=[
          "mytool wireguard install",
          "mytool wireguard install --endpoint 1.2.3.4 --port 51820 --address 10.0.0.1/24",
      ])
def install(ctx, o) -> int:
    if not ctx.profile.has_apt:
        ui.err("只实现了 apt 路径（Ubuntu/Debian）")
        return 1

    res = ctx.run(["apt-get", "install", "-y", "wireguard"], sudo=True, timeout=600, check=False)
    if not ctx.dry_run and not res.ok:
        ui.err("WireGuard 安装失败，检查 apt 源/网络后重试")
        return 1

    ctx.write_text(SYSCTL_FILE, "net.ipv4.ip_forward = 1\n", sudo=True, backup=False)
    ctx.run(["sysctl", "--system"], sudo=True)

    if not o["endpoint"]:
        ui.ok("WireGuard 已安装（未生成服务端配置；加 --endpoint <公网IP/域名> 可一并配置）")
        return 0

    try:
        net = ipaddress.ip_interface(o["address"]).network
    except ValueError:
        ui.err(f"地址格式不对: {o['address']}（示例 10.8.0.1/24）")
        return 1
    if o["port"] <= 0 or o["port"] > 65535:
        ui.err("端口需在 1-65535 之间")
        return 1

    priv, pub = _keypair(ctx)
    iface = _egress(ctx)
    conf = f"""[Interface]
Address = {o['address']}
ListenPort = {o['port']}
PrivateKey = {priv}
PostUp = iptables -A FORWARD -i %i -j ACCEPT; iptables -A FORWARD -o %i -j ACCEPT; iptables -t nat -A POSTROUTING -s {net} -o {iface} -j MASQUERADE
PostDown = iptables -D FORWARD -i %i -j ACCEPT; iptables -D FORWARD -o %i -j ACCEPT; iptables -t nat -D POSTROUTING -s {net} -o {iface} -j MASQUERADE
"""
    meta = (f"ENDPOINT={o['endpoint']}\nPORT={o['port']}\nADDRESS={o['address']}\n"
            f"NETWORK={net}\nDNS={o['dns']}\nSERVER_PUBKEY={pub}\nEGRESS={iface}\n")

    ctx.run(["install", "-d", "-m", "700", CONF_DIR], sudo=True)
    ctx.write_text(CONF_FILE, conf, mode="600", sudo=True, backup=True)
    ctx.write_text(META_FILE, meta, mode="600", sudo=True, backup=False)
    ctx.run(["systemctl", "enable", "--now", "wg-quick@wg0"], sudo=True)

    if ctx.dry_run:
        ui.info("dry-run：未写入配置、未启用服务")
    else:
        ui.ok(f"服务端配置已写入 {CONF_FILE}（{o['address']} / UDP {o['port']}）")
        ui.info("下一步: mytool wireguard client --name <名字> --out client.conf")
    ui.info(f"公网地址: {o['endpoint']}:{o['port']}（云安全组/防火墙需放行 UDP {o['port']}）")
    return 0


@task("wireguard.status", desc="WireGuard 服务状态与已连接 peer")
def status(ctx, o) -> int:
    if not ctx.dry_run and not ctx.has("wg"):
        ui.err("WireGuard 还没装：mytool wireguard install")
        return 1
    ui.section("服务")
    ctx.run(["systemctl", "status", "wg-quick@wg0", "--no-pager", "-n", "5"], capture=False)
    ui.section("Peer")
    ctx.run(["wg", "show"], capture=False)
    return 0


@task("wireguard.client", desc="新增客户端 peer，自动存配置并直接出二维码（手机扫码即用）",
      params=[
          Param("name", required=True, help="客户端名，如 phone / laptop"),
          Param("address", default="", help="客户端隧道地址，留空自动取网段内下一个空闲地址"),
          Param("out", default="", help="配置写到这个文件（默认 /etc/wireguard/clients/<name>.conf）"),
          Param("qr", kind="bool", help="显示二维码（终端下默认就会显示；没装 qrencode 会自动装）"),
          Param("mode", default="split", choices=("full", "split"),
                help="split=默认，只有 VPN 网段走隧道，不动公网路由；full=全部流量走 VPN（会接管客户端 IPv4 默认路由）"),
      ],
      needs_root=True, danger="caution",
      examples=[
          "mytool wireguard client --name phone",
          "mytool wireguard client --name laptop --mode full",
          "mytool wireguard client --name tablet --out tablet.conf",
      ])
def client(ctx, o) -> int:
    if ctx.dry_run:
        meta = _parse_meta("")
        conf = ""
    else:
        meta = _parse_meta(_read(ctx, META_FILE))
        conf = _read(ctx, CONF_FILE)
        if not conf.strip():
            ui.err("服务端配置不存在，先执行: mytool wireguard install --endpoint <公网IP/域名>")
            return 1

    try:
        net = ipaddress.ip_network(meta["NETWORK"])
        server_ip = ipaddress.ip_interface(meta["ADDRESS"]).ip
    except ValueError:
        ui.err("服务端配置里的地址字段无法解析")
        return 1

    used = set(re.findall(r"AllowedIPs\s*=\s*([0-9.]+)", conf))
    if o["address"]:
        try:
            client_ip = ipaddress.ip_interface(o["address"]).ip
        except ValueError:
            ui.err("客户端地址格式不对")
            return 1
    else:
        client_ip = None
        for cand in net.hosts():
            if cand != server_ip and str(cand) not in used:
                client_ip = cand
                break
        if client_ip is None:
            ui.err("网段里没有空闲地址了，用 --address 指定或换更大的网段")
            return 1

    if str(client_ip) in used:
        ui.err(f"{client_ip} 已被占用")
        return 1

    cpriv, cpub = _keypair(ctx)
    if o["mode"] == "full":
        allowed = "0.0.0.0/0"
        dns_line = f"DNS = {meta['DNS']}\n"
    else:
        allowed = meta["NETWORK"]
        dns_line = ""
    client_conf = f"""[Interface]
PrivateKey = {cpriv}
Address = {client_ip}/32
{dns_line}
[Peer]
PublicKey = {meta['SERVER_PUBKEY']}
Endpoint = {meta['ENDPOINT']}:{meta['PORT']}
AllowedIPs = {allowed}
PersistentKeepalive = 25
"""
    new_conf = conf.rstrip() + f"\n\n# client: {o['name']}\n[Peer]\nPublicKey = {cpub}\nAllowedIPs = {client_ip}/32\n"

    if not ctx.dry_run:
        ctx.write_text(CONF_FILE, new_conf, mode="600", sudo=True, backup=True)
        ctx.run(["/bin/bash", "-c", "wg syncconf wg0 <(wg-quick strip wg0)"], sudo=True,
                timeout=60, check=False)

    out = o["out"]
    if not out:
        out = f"{CLIENT_DIR}/{o['name']}.conf"
        ctx.run(["install", "-d", "-m", "700", CLIENT_DIR], sudo=True)
    ctx.write_text(out, client_conf, mode="600", backup=False)
    if ctx.dry_run:
        ui.section("客户端配置（预演）")
        print(client_conf)

    show_qr = o["qr"] or (not ctx.dry_run and sys.stdout.isatty())
    if show_qr:
        if ctx.dry_run:
            ui.dry("qrencode -t ansiutf8 < 客户端配置")
        else:
            if not ctx.has("qrencode") and o["qr"]:
                ctx.run(["apt-get", "install", "-y", "qrencode"], sudo=True, timeout=300, quiet=True)
            if ctx.has("qrencode"):
                ui.section("手机扫码：WireGuard App → + → 扫描二维码")
                ctx.run(["qrencode", "-t", "ansiutf8"], input_text=client_conf,
                        capture=False, check=False)
            elif o["qr"]:
                ui.warn("qrencode 没装上，改用配置文件导入")
            else:
                ui.warn("没装 qrencode，未显示二维码（加 --qr 会自动安装）")

    if ctx.dry_run:
        ui.info("dry-run：未改动服务端配置")
    else:
        ui.ok(f"已添加 peer {o['name']} → {client_ip}/32")
        if o["mode"] == "full":
            ui.warn("full 模式：客户端所有 IPv4 会走 VPN，服务端必须能握手 + NAT 出网，否则客户端会断网")
        ui.info(f"配置已保存: {out}")
        ui.info(f"电脑导入: scp root@{meta['ENDPOINT']}:{out} .")
    return 0
