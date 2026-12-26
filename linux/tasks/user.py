"""用户管理：建用户、给 sudo、删除。"""

from __future__ import annotations

from linux import ui
from linux.registry import Param, task


@task("user.add", desc="创建用户并（可选）授予 sudo",
      params=[Param("name", required=True, help="用户名"),
              Param("shell", default="/bin/bash", help="登录 shell"),
              Param("sudo", kind="bool", help="加入 sudo 组"),
              Param("key", default="", help="公钥字符串或文件路径")],
      needs_root=True, danger="caution")
def add(ctx, o) -> int:
    name = o["name"]
    if not ctx.dry_run and ctx.ok_cmd(["id", name]):
        ui.skip(f"{name} 已存在")
    else:
        ctx.run(["useradd", "-m", "-s", o["shell"], name], sudo=True, check=True)
        ui.ok(f"{name} 已创建（密码未设置，用 passwd {name}）")
    if o["sudo"]:
        ctx.run(["usermod", "-aG", "sudo", name], sudo=True)
        ui.ok("已加入 sudo 组")
    if o["key"]:
        key = o["key"]
        if not ctx.dry_run and __import__("os").path.exists(key):
            with open(key, "r", encoding="utf-8") as fh:
                key = fh.read().strip()
        home = f"/home/{name}"
        ctx.run(["mkdir", "-p", f"{home}/.ssh"], sudo=True)
        ctx.run(["bash", "-c", f"echo '{key}' > {home}/.ssh/authorized_keys"], sudo=True)
        ctx.run(["chown", "-R", f"{name}:{name}", f"{home}/.ssh"], sudo=True)
        ctx.run(["chmod", "700", f"{home}/.ssh"], sudo=True)
        ctx.run(["chmod", "600", f"{home}/.ssh/authorized_keys"], sudo=True)
        ui.ok("公钥已写入")
    return 0


@task("user.sudo", desc="授予/收回 sudo 权限",
      params=[Param("name", required=True, help="用户名"),
              Param("revoke", kind="bool", help="收回权限")],
      needs_root=True, danger="caution")
def sudo(ctx, o) -> int:
    if o["revoke"]:
        ctx.run(["gpasswd", "-d", o["name"], "sudo"], sudo=True)
        ui.ok(f"已收回 {o['name']} 的 sudo")
    else:
        ctx.run(["usermod", "-aG", "sudo", o["name"]], sudo=True, check=True)
        ui.ok(f"{o['name']} 已加入 sudo")
    return 0


@task("user.del", desc="删除用户（可选保留家目录）",
      params=[Param("name", required=True, help="用户名"),
              Param("keep_home", kind="bool", help="保留家目录")],
      needs_root=True, danger="high")
def delete(ctx, o) -> int:
    if not ctx.confirm(f"确认删除用户 {o['name']}？"):
        return 0
    argv = ["userdel"]
    if not o["keep_home"]:
        argv.append("-r")
    ctx.run(argv + [o["name"]], sudo=True, check=True)
    ui.ok("已删除")
    return 0
