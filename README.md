# mytool

两份独立工具集，一个仓库。`linux/` 只管 Linux，`windows/` 只管 Windows，互不 import 一行代码。
编译后是两个互不相干的二进制：

| 产物 | 平台 | 内容 |
|---|---|---|
| `dist/mytool-linux-amd64` | Linux | 只含 `linux/` 包的字节码 |
| `dist/mytool-windows-amd64.exe` | Windows | 只含 `windows/` 包的字节码 |

## 快速开始

直接下载 Release 产物（不用装 Python）：

```bash
# Linux
curl -fL -o mytool https://github.com/SandTripper/MyTool/releases/latest/download/mytool-linux-amd64
chmod +x mytool
./mytool init --dry-run
```

Windows 下载 `mytool-windows-amd64.exe`，放到 PATH 里直接用。

或者 `pip` 安装（Linux 上提供 `mytool` 命令，Windows 上同样可用）：

```bash
pip install git+https://github.com/SandTripper/MyTool.git
mytool init --dry-run
```

从源码运行 / 本地编译：

```bash
# 源码运行（开发时）
python3 -m linux.bin doctor
python3 -m linux.bin init --dry-run
python3 -m linux.bin init --with-docker --with-zsh --apply

# 编译产物
python3 build.py linux          # 出 dist/mytool-linux-amd64
./dist/mytool-linux-amd64 doctor
```

Windows 把 `python3` 换成 `python`，`linux.bin` 换成 `windows.bin`：

```powershell
python -m windows.bin doctor
python -m windows.bin activate --method check
python -m windows.bin activate --method kms --kms-host kms.example.com
python -m windows.bin activate --method kms --apply
```

## 默认直接执行

命令默认**真的执行**。想先看一遍加 `--dry-run`，它会打印将要执行的每一条命令而不碰系统。
写系统文件前自动备份成 `<file>.bak.<时间戳>`，每次执行的完整日志落在：

- Linux: `~/.local/state/mytool/logs/`
- Windows: `%LOCALAPPDATA%\mytool\logs\`

## 命令一览

### Linux

| 命令 | 说明 |
|---|---|
| `init` | 新机初始化：拉取并执行 [InitSystem/init_ubuntu22.sh](https://github.com/SandTripper/InitSystem)，11 个交互 y/n 全部参数化 |
| `service create\|ls\|status\|logs\|restart\|rm\|timer` | systemd 服务全生命周期 |
| `pkg mirror\|install\|clean\|hold` | apt 换源、装包、清理、锁版本 |
| `net info\|ports\|ufw\|proxy` | 网卡、端口、防火墙、代理 |
| `sec audit\|fail2ban\|sshkey` | 安全基线、防爆破、密钥 |
| `user add\|sudo\|del` | 用户与权限 |
| `docker install\|clean` | docker-ce 安装与清理 |
| `wireguard install\|status\|client` | 安装 WireGuard；`--endpoint` 时生成服务端 `wg0.conf` + 开机自启 + IPv4 转发；`client` 添加 peer 并输出客户端配置/二维码 |
| `doctor` | 环境自检（只读） |

WireGuard 示例：

```bash
mytool wireguard install --endpoint <公网IP或域名> --port 51820 --address 10.0.0.1/24
mytool wireguard status
mytool wireguard client --name phone        # 默认 split：只有 VPN 网段(10.0.0.0/24)走隧道，公网路由不动；自动存 /etc/wireguard/clients/phone.conf 并出二维码
mytool wireguard client --name laptop --mode full    # 显式全隧道：所有 IPv4 走 VPN，客户端需能握手且服务端 NAT 正常
```

`init` 直接跑上游脚本，但不用手动敲 11 次 y/n：

```bash
mytool init                                  # 全默认（全 n / swap 0），只看会做什么？
mytool init --dry-run                        # 预演：脚本 sha256 + 11 个答案 + 将执行的命令
mytool init --change-apt --change-pip --swap-mb 2048 --with-docker
mytool init --with-mysql --with-zsh --with-frp -y
mytool init --interactive                    # 原样执行，脚本自己问
mytool init --offline                        # 不联网，用打包在二进制里的副本
mytool init --show                           # 只打印脚本内容和答案，不执行
```

| 参数 | 对应脚本里的提问 |
|---|---|
| `--disable-ufw` | disable the firewall (ufw) |
| `--change-dns` | change dns |
| `--swap-mb N` | swapfile size (MB) |
| `--change-apt` | change apt repos |
| `--change-pip` | change pip/pip3 repos |
| `--with-mysql` | install mysql |
| `--with-docker` | install docker |
| `--with-zsh` | install oh-my-zsh |
| `--with-speedtest` | install speedtest |
| `--with-sshkey` | install mypubkey |
| `--with-frp` | install frp_server |

答案按脚本 `read` 的顺序拼成 stdin 喂进去，脚本本身不做任何修改；
拉取失败自动回落内置副本，并提示两者 sha256 是否一致。

### Windows

| 命令 | 说明 |
|---|---|
| `activate` | 激活：`check` / `kms` / `kms38` / `hwid` / `setkey`，生成可读的 `.ps1` 并可选执行 |
| `service create\|ls\|restart\|rm` | sc.exe 服务管理 |
| `init` | 长路径 / 显示扩展名 / 电源计划 / 关休眠 / 时区 / 开发者模式 / winget 批量装 |
| `debloat` | 移除预装 Appx 与遥测任务 |
| `defender` | Defender 状态与排除项 |
| `doctor` | 环境自检 |

`activate` 每个方法都会先渲染出完整脚本给你看，确认后才写盘、才执行：

```powershell
mytool activate --method kms38 --out C:\tmp\kms38.ps1
```

## 构建

```bash
python3 build.py            # 编当前平台
python3 build.py all        # 编所有本机能编的
python3 build.py linux --clean
```

**PyInstaller 不支持交叉编译**：Windows 的 `.exe` 必须在 Windows 上编，Linux 的 ELF 必须在 Linux 上编。
所以 `all` 在本机只会产出本平台那一份，另一个由 `.github/workflows/build.yml` 的 matrix 出包：

```bash
git tag v0.1.6 && git push origin v0.1.6   # CI 自动出两个产物并挂 Release
```

## 加一个新命令

三步，CLI 子命令 / `--help` / 参数校验 / dry-run / 日志全部自动获得。

```python
# linux/tasks/xxx.py
from linux.registry import Param, task

@task("xxx.do", desc="干点什么",
      params=[Param("name", required=True, help="名字")],
      needs_root=True, danger="caution")
def do(ctx, o):
    ctx.write_text(f"/etc/xxx/{o['name']}.conf", "content\n", sudo=True, backup=True)
    ctx.run(["systemctl", "reload", "xxx"], sudo=True, check=True)
    return 0
```

然后在 `linux/tasks/__init__.py` 加一行 `from linux.tasks import xxx`（PyInstaller 靠这条静态导入链收集代码）。

## 设计约定

1. **两边零共享**。`linux/` 里出现 `windows` 一词（哪怕 import）就是 bug，`tests/test_smoke.py` 会拦。
2. **幂等**。写文件内容相同就跳过，所以 `init` 可以反复跑、断了能续。
3. **默认落地，预演靠 `--dry-run`**。危险动作（`danger="high"`）执行前仍要确认，非终端环境必须 `-y`。
4. **危险任务分级**。`danger="high"` 的命令会额外确认，`needs_root` 会提示提权方式。
5. **可读产物优先**。Windows 激活生成的 `.ps1` 逐行可读，不混淆、不藏东西。
