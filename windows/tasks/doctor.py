"""Windows 自检：版本、SKU、权限、激活、关键组件。"""

from __future__ import annotations

import os
import shutil

from windows import ui
from windows.registry import task


@task("doctor", desc="环境自检：版本 / SKU / 管理员 / 激活 / winget")
def doctor(ctx, o) -> int:
    p = ctx.profile
    ui.section("系统")
    ui.table(["项目", "值"], [
        ["产品", p.product_name or "-"],
        ["版本", p.display_version or "-"],
        ["内部版本", p.build or "-"],
        ["SKU", p.edition or "-"],
        ["架构", p.arch],
        ["计算机名", p.computer],
        ["当前用户", p.user],
        ["管理员", "是" if p.is_admin else ui.red("否")],
    ])

    ui.section("组件")
    ui.table(["组件", "路径"], [
        ["powershell", shutil.which("powershell") or ui.red("缺失")],
        ["winget", shutil.which("winget") or ui.yellow("未安装")],
        ["sc.exe", shutil.which("sc.exe") or "-"],
        ["slmgr", shutil.which("slmgr.vbs") or "-"],
    ])

    ui.section("激活状态")
    if ctx.dry_run:
        ui.dry("跳过（dry-run 不查询）")
    else:
        res = ctx.ps(
            "Get-CimInstance SoftwareLicensedProduct | "
            "Select-Object Name, Description, LicenseStatus | Format-List"
        )
        for line in res.out.splitlines():
            if line.strip():
                print("  " + line.strip())
        status = ctx.ps("(Get-CimInstance SoftwareLicensedProduct).LicenseStatus")
        code = status.out.strip().splitlines()[-1].strip() if status.out.strip() else "?"
        mapping = {"0": "未激活", "1": "已激活", "2": "宽限期", "5": "通知模式", "6": "扩展宽限期"}
        ui.info(f"LicenseStatus = {code} ({mapping.get(code, '未知')})")

    ui.section("路径")
    print("  " + ui.dim(f"日志 {ctx.log_path}"))
    print("  " + ui.dim(f"当前目录 {os.getcwd()}"))

    ctx.record("doctor", {"profile": p.as_dict()})
    return 0
