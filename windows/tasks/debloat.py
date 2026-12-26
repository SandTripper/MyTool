"""精简预装：移除 Appx、关闭遥测计划任务。"""

from __future__ import annotations

from windows import ui
from windows.registry import Param, task

BLOAT = [
    "Microsoft.3DBuilder", "Microsoft.BingWeather", "Microsoft.BingNews",
    "Microsoft.GetHelp", "Microsoft.Getstarted", "Microsoft.MicrosoftSolitaireCollection",
    "Microsoft.People", "Microsoft.WindowsFeedbackHub", "Microsoft.XboxApp",
    "Microsoft.XboxGamingOverlay", "Microsoft.ZuneMusic", "Microsoft.ZuneVideo",
    "Microsoft.MicrosoftOfficeHub", "Microsoft.SkypeApp", "Microsoft.YourPhone",
    "Microsoft.MixedReality.Portal", "Microsoft.WindowsMaps", "Microsoft.Todos",
]


@task("debloat", desc="移除预装 Appx 与遥测计划任务",
      params=[Param("list", kind="bool", help="只列出将要移除的应用"),
              Param("keep", default="", help="保留的应用名，逗号分隔"),
              Param("all_users", kind="bool", help="对所有用户移除")],
      needs_root=True, danger="high",
      examples=["mytool debloat --list", "mytool debloat --apply"])
def debloat(ctx, o) -> int:
    keep = {x.strip() for x in o["keep"].split(",") if x.strip()}
    targets = [b for b in BLOAT if b not in keep]

    if o["list"] or ctx.dry_run:
        ui.table(["应用"], [[t] for t in targets])
        ui.info(f"共 {len(targets)} 个")
        return 0

    if not ctx.require_admin():
        return 1

    removed = 0
    for app in targets:
        scope = "-AllUsers" if o["all_users"] else ""
        res = ctx.ps(
            f"Get-AppxPackage {scope} -Name '{app}' | Remove-AppxPackage "
            "-ErrorAction SilentlyContinue; "
            f"Get-AppxProvisionedPackage -Online | Where-Object DisplayName -eq '{app}' | "
            "Remove-AppxProvisionedPackage -Online -ErrorAction SilentlyContinue",
            quiet=True, timeout=120,
        )
        if res.ok:
            removed += 1

    ctx.ps("Disable-ScheduledTask -TaskName 'Microsoft Compatibility Appraiser' "
           "-ErrorAction SilentlyContinue | Out-Null", quiet=True)

    ui.ok(f"已处理 {removed}/{len(targets)} 个应用")
    ui.info("部分应用需要注销后彻底消失")
    return 0
