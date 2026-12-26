"""Defender：排除项管理与状态查询。"""

from __future__ import annotations

from windows import ui
from windows.registry import Param, task


@task("defender", desc="Defender 状态与排除项（add / list / remove）",
      params=[
          Param("action", default="list", choices=("list", "add", "remove"), help="动作"),
          Param("path", default="", help="路径或进程，逗号分隔"),
      ],
      needs_root=True, danger="high",
      examples=['mytool defender --action add --path "C:\\tools,D:\\build" --apply'])
def defender(ctx, o) -> int:
    if o["action"] == "list":
        if ctx.dry_run:
            ui.dry("Get-MpPreference | Select ExclusionPath, ExclusionProcess")
            return 0
        res = ctx.ps(
            "$p = Get-MpPreference; "
            "Write-Output ('路径: ' + ($p.ExclusionPath -join ', ')); "
            "Write-Output ('进程: ' + ($p.ExclusionProcess -join ', ')); "
            "$s = Get-MpComputerStatus; "
            "Write-Output ('实时保护: ' + $s.RealTimeProtectionEnabled); "
            "Write-Output ('篡改保护: ' + $s.IsTamperProtected)"
        )
        for line in res.out.splitlines():
            if line.strip():
                print("  " + line.strip())
        return 0

    paths = [p.strip() for p in o["path"].split(",") if p.strip()]
    if not paths:
        ui.err("--path 不能为空")
        return 1
    if not ctx.require_admin():
        return 1

    verb = "Add-MpPreference" if o["action"] == "add" else "Remove-MpPreference"
    for p in paths:
        ctx.ps(f"{verb} -ExclusionPath '{p}'", check=False, timeout=60)
        ui.ok(f"{o['action']}: {p}")

    if o["action"] == "add":
        ui.warn("排除目录内的文件不会被 Defender 扫描，确认你知道后果")
    return 0
