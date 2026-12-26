"""Windows 激活：KMS / KMS38 / HWID / 手动序列号，产脚本 + 可选执行。

设计：工具不藏东西。每个方法生成一份可读的 .ps1，自己能看到它干了什么，
拷走也能在离线机上跑。--apply 才在当前机器执行。
"""

from __future__ import annotations

import os
from pathlib import Path

from windows import ui
from windows.registry import Param, task

# 公开的 GVLK（KMS 客户端安装密钥），用于 KMS / KMS38 激活
GVLK = {
    "Professional": "W269N-WFGWX-YVC9B-4J6C9-T83GX",
    "ProfessionalN": "MH37W-N47XK-V7XM9-C7227-GCQG9",
    "ProfessionalWorkstation": "NRG8B-VKK3Q-CXVCJ-9G2XF-6Q84J",
    "ProfessionalEducation": "6TP4R-GNPTD-KYYHQ-7B7DP-J447Y",
    "Education": "NW6C2-QMPVW-D7KKK-3GKT6-VCFB2",
    "EducationN": "2WH4N-8QGBV-H22JP-CT43Q-MDWWJ",
    "Enterprise": "NPPR9-FWDCX-D2C8J-H872K-2YT43",
    "EnterpriseN": "DPH2V-TTNVB-4X9Q3-TJR4H-KHJW4",
    "EnterpriseS": "M7XTQ-FN8P6-TTKYV-9D4CC-J462D",       # LTSC 2019/2021
    "IoTEnterprise": "XQQYW-NFFMW-XJPBH-K8732-CKFFD",
    "Home": "TX9XD-98N7V-6WMQ6-BX7FG-H8Q99",
    "HomeN": "3KHY7-WNT83-DGQKR-F7HPR-844BM",
    "HomeSingleLanguage": "7HNRX-D7KGG-3K4RQ-4WPJ4-YTDFH",
    "CoreSingleLanguage": "7HNRX-D7KGG-3K4RQ-4WPJ4-YTDFH",
    "ServerStandard": "VDYBN-27WPP-V4HQT-9VMD4-VMK7H",     # 2022
    "ServerDatacenter": "WX4NM-KYWYW-QJJR4-XV3QB-6VM33",
}

DEFAULT_KMS = "kms.digiboy.ir"

HEADER = """# mytool 生成 · 方法: {method}
# 目标: {edition}  生成时间: {ts}
# 说明: 逐行可读，删掉任意一行都会改变行为，跑之前先看一遍。
$ErrorActionPreference = 'Continue'
$SLMGR = "$env:SystemRoot\\System32\\slmgr.vbs"
function Invoke-Slmgr {{ param([string[]]$A) cscript //nologo $SLMGR @A }}
"""

KMS_BODY = """
Write-Host "[1/4] 安装 GVLK: {key}"
Invoke-Slmgr @('/ipk', '{key}')

Write-Host "[2/4] 指定 KMS 主机: {host}"
Invoke-Slmgr @('/skms', '{host}')

Write-Host "[3/4] 请求激活"
Invoke-Slmgr @('/ato')

Write-Host "[4/4] 验证"
Invoke-Slmgr @('/xpr')
"""

KMS38_BODY = """
Write-Host "[1/5] 安装 GVLK: {key}"
Invoke-Slmgr @('/ipk', '{key}')

Write-Host "[2/5] 清理已有 KMS 设置"
Invoke-Slmgr @('/ckms')

Write-Host "[3/5] 写入到期时间 2038-01-19"
$kp = 'HKLM:\\SOFTWARE\\Microsoft\\Windows NT\\CurrentVersion\\SoftwareProtectionPlatform'
Set-ItemProperty -Path $kp -Name 'KeyManagementServiceExpiration' -Value 2147483647 -Type DWord -Force
Set-ItemProperty -Path $kp -Name 'KeyManagementServiceName' -Value '127.0.0.2' -Type String -Force
Set-ItemProperty -Path $kp -Name 'KeyManagementServicePort' -Value '1688' -Type String -Force

Write-Host "[4/5] 触发激活"
Invoke-Slmgr @('/ato')

Write-Host "[5/5] 验证"
Invoke-Slmgr @('/xpr')
Write-Host "预期: 到期时间显示到 2038 年"
"""

HWID_BODY = """
Write-Host "[1/3] 下载 MAS 激活脚本"
$tmp = Join-Path $env:TEMP 'MAS_AIO.cmd'
Invoke-WebRequest -Uri 'https://massgrave.dev/get' -OutFile $tmp -UseBasicParsing

Write-Host "[2/3] 以管理员权限运行（在弹出窗口选 HWID）"
Start-Process -FilePath $tmp -Verb RunAs -Wait

Write-Host "[3/3] 验证"
Invoke-Slmgr @('/xpr')
Write-Host "HWID 成功后是「永久激活」，无需 KMS 续期"
"""

SETKEY_BODY = """
Write-Host "[1/3] 安装密钥: {key}"
Invoke-Slmgr @('/ipk', '{key}')

Write-Host "[2/3] 指定 KMS: {host}"
Invoke-Slmgr @('/skms', '{host}')

Write-Host "[3/3] 验证"
Invoke-Slmgr @('/dli')
"""


def _pick_key(ctx, explicit: str) -> str:
    if explicit:
        return explicit
    ed = ctx.profile.edition or "Professional"
    if ed in GVLK:
        return GVLK[ed]
    for k in GVLK:
        if ed.lower().startswith(k.lower()):
            return GVLK[k]
    return GVLK["Professional"]


def _build(method: str, key: str, kms: str, edition: str) -> str:
    import datetime as dt

    head = HEADER.format(method=method, edition=edition,
                         ts=dt.datetime.now().strftime("%Y-%m-%d %H:%M:%S"))
    body = {
        "kms": KMS_BODY,
        "kms38": KMS38_BODY,
        "hwid": HWID_BODY,
        "setkey": SETKEY_BODY,
    }[method]
    return head + body.format(key=key, host=kms)


def _status(ctx) -> str:
    res = ctx.ps("(Get-CimInstance SoftwareLicensedProduct).LicenseStatus")
    return res.out.strip().splitlines()[-1].strip() if res.out.strip() else "?"


@task("activate", desc="Windows 激活：kms / kms38 / hwid / setkey / check",
      params=[
          Param("method", default="check",
                choices=("check", "kms", "kms38", "hwid", "setkey"),
                help="激活方式"),
          Param("kms_host", default=DEFAULT_KMS, help="KMS 主机"),
          Param("key", default="", help="手动指定密钥（默认按 SKU 选 GVLK）"),
          Param("out", default="", help="脚本输出路径，默认 ./activate-<method>.ps1"),
      ],
      needs_root=True, danger="high",
      examples=["mytool activate --method check",
                "mytool activate --method kms --kms-host kms.example.com",
                "mytool activate --method kms --apply"])
def activate(ctx, o) -> int:
    method = o["method"]
    key = _pick_key(ctx, o["key"])

    if method == "check":
        if ctx.dry_run:
            ui.info(f"将查询激活状态（SKU: {ctx.profile.edition or '未知'}）")
            ui.info(f"默认密钥: {key}")
            return 0
        code = _status(ctx)
        mapping = {"0": "未激活", "1": "已激活", "2": "宽限期", "5": "通知模式", "6": "扩展宽限期"}
        ui.table(["项目", "值"], [
            ["SKU", ctx.profile.edition],
            ["LicenseStatus", code],
            ["状态", mapping.get(code, "未知")],
        ])
        return 0

    script = _build(method, key, o["kms_host"], ctx.profile.edition)
    out = Path(o["out"] or f"activate-{method}.ps1")

    ui.section("脚本预览")
    for line in script.splitlines():
        print("  " + ui.dim(line))
    ui.section("落地")
    ctx.write_text(out, script, backup=True)
    if not ctx.dry_run:
        ui.ok(f"脚本已生成: {out.resolve()}")
        ui.info(f"目标机执行: powershell -ExecutionPolicy Bypass -File \"{out.name}\"")

    if not ctx.dry_run and ctx.confirm(f"现在就在本机执行 activate-{method}？"):
        if not ctx.require_admin("激活需要管理员权限"):
            return 1
        res = ctx.ps(script, capture=False, timeout=300)
        ui.info(f"退出码 {res.code}")
        code = _status(ctx)
        ui.table(["验证", "值"], [["LicenseStatus", code]])
        return 0 if code == "1" else 1

    if method == "hwid":
        ui.warn("HWID 依赖微软服务器在线校验，离线机器请用 kms38")
    if method == "kms":
        ui.warn(f"KMS 激活 180 天到期，需要定期续期（默认 KMS: {o['kms_host']}）")
    return 0
