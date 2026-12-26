#!/bin/bash
# Ubuntu 22.04 / 24.04 服务器初始化脚本（按 /etc/os-release 的代号自动适配软件源与包名）
# 用法: sudo bash init_ubuntu22.sh

set -euo pipefail

# 检查 root 权限
if [ "$(id -u)" -ne 0 ]; then
    echo "错误: 请以 root 用户运行本脚本" >&2
    exit 1
fi

# 只支持 Ubuntu 22.04 (jammy) / 24.04 (noble)，避免把跨版本软件源写进系统
# shellcheck disable=SC1091
. /etc/os-release
CODENAME="${VERSION_CODENAME:-}"
case "$CODENAME" in
    jammy|noble) ;;
    *)
        echo "错误: 仅支持 Ubuntu 22.04 (jammy) / 24.04 (noble)，当前: ${PRETTY_NAME:-unknown}" >&2
        exit 1
        ;;
esac

# --- 交互式询问 ---
read -r -p "Do you want to disable the firewall (ufw)? (y/n): " stop_firewalld
read -r -p "Do you want to change dns? (y/n): " change_dns
read -r -p "How much swapfile do you want to make (unit: MB, 0 to skip)? " make_swapfile
read -r -p "Do you want to change apt repos? (y/n): " change_apt_repos
read -r -p "Do you want to change pip/pip3 repos? (y/n): " change_pip_repos
read -r -p "Do you want to install mysql? (y/n): " install_mysql
read -r -p "Do you want to install docker? (y/n): " install_docker
read -r -p "Do you want to install oh-my-zsh? (y/n): " oh_my_zsh
read -r -p "Do you want to install speedtest? (y/n): " install_speedtest
read -r -p "Do you want to install mypubkey? (y/n): " install_mypubkey
read -r -p "Do you want to install frp_server? (y/n): " install_frp_server

# 空输入按 n 处理
stop_firewalld=${stop_firewalld:-n}
change_dns=${change_dns:-n}
change_apt_repos=${change_apt_repos:-n}
change_pip_repos=${change_pip_repos:-n}
install_mysql=${install_mysql:-n}
install_docker=${install_docker:-n}
oh_my_zsh=${oh_my_zsh:-n}
install_speedtest=${install_speedtest:-n}
install_mypubkey=${install_mypubkey:-n}
install_frp_server=${install_frp_server:-n}

# 改时区
timedatectl set-timezone Asia/Shanghai || true

# 禁用防火墙 (Ubuntu 默认防火墙为 ufw，firewalld 仅存在于 RHEL 系发行版)
if [ "$stop_firewalld" = "y" ]; then
    systemctl stop ufw || true
    systemctl disable ufw || true
    echo "[INFO] 已禁用 ufw 防火墙"
fi

# 替换 dns: /etc/resolv.conf 由 systemd-resolved 管理，直接覆盖重启后会被还原，需修改 resolved.conf
if [ "$change_dns" = "y" ]; then
    sed -i '/^DNS=/d; /^FallbackDNS=/d' /etc/systemd/resolved.conf || true
    cat <<EOF >> /etc/systemd/resolved.conf
[Resolve]
DNS=119.29.29.29 114.114.114.114 1.1.1.1
FallbackDNS=114.114.114.114 1.1.1.1
EOF
    systemctl restart systemd-resolved || true
    echo "[INFO] 已修改 DNS 为 119.29.29.29 / 114.114.114.114 / 1.1.1.1"
fi

# 创建 swap (单位 MB，输入 0 或留空则跳过)
if [[ "$make_swapfile" =~ ^[0-9]+$ ]] && [ "$make_swapfile" != "0" ]; then
    if [ -e /swapfile ]; then
        echo "[WARN] /swapfile 已存在，跳过创建"
    else
        dd if=/dev/zero of=/swapfile bs=1M count="$make_swapfile"
        chmod 600 /swapfile
        mkswap /swapfile
        swapon /swapfile
        # 追加而非覆盖，避免丢失原有 fstab 挂载项
        if ! grep -q '/swapfile' /etc/fstab; then
            echo '/swapfile none swap sw 0 0' >> /etc/fstab
        fi
        # 降低系统对 swap 的使用倾向
        echo 'vm.swappiness=10' > /etc/sysctl.d/99-swappiness.conf
        sysctl -w vm.swappiness=10 || true
        echo "[INFO] 已创建 ${make_swapfile}MB swap 并写入 fstab"
    fi
else
    echo "[INFO] 跳过 swap 创建"
fi

# 移除 needrestart，避免 apt 安装时弹出"重启服务"交互提示导致脚本卡死
apt purge needrestart -y || true

# 替换 apt 国内源
if [ "$change_apt_repos" = "y" ]; then
    cp -n /etc/apt/sources.list /etc/apt/sources.list.old 2>/dev/null || true
    # 默认源是 deb822 格式 (ubuntu.sources)，需一并禁用，否则官方源仍然生效
    if [ -f /etc/apt/sources.list.d/ubuntu.sources ]; then
        mv /etc/apt/sources.list.d/ubuntu.sources /etc/apt/sources.list.d/ubuntu.sources.bak
    fi
    tee /etc/apt/sources.list > /dev/null <<EOF
deb http://mirrors.aliyun.com/ubuntu/ ${CODENAME} main restricted universe multiverse
deb-src http://mirrors.aliyun.com/ubuntu/ ${CODENAME} main restricted universe multiverse
deb http://mirrors.aliyun.com/ubuntu/ ${CODENAME}-security main restricted universe multiverse
deb-src http://mirrors.aliyun.com/ubuntu/ ${CODENAME}-security main restricted universe multiverse
deb http://mirrors.aliyun.com/ubuntu/ ${CODENAME}-updates main restricted universe multiverse
deb-src http://mirrors.aliyun.com/ubuntu/ ${CODENAME}-updates main restricted universe multiverse
deb http://mirrors.aliyun.com/ubuntu/ ${CODENAME}-proposed main restricted universe multiverse
deb-src http://mirrors.aliyun.com/ubuntu/ ${CODENAME}-proposed main restricted universe multiverse
deb http://mirrors.aliyun.com/ubuntu/ ${CODENAME}-backports main restricted universe multiverse
deb-src http://mirrors.aliyun.com/ubuntu/ ${CODENAME}-backports main restricted universe multiverse
EOF
    apt-get update
fi

# 基础软件安装 (若未换源则先更新软件索引)
if [ "$change_apt_repos" != "y" ]; then
    apt-get update
fi
apt install -y wget netcat-openbsd iftop vim net-tools python3 screen gzip zip unzip nginx git curl python3-pip

# 替换 pip 国内源
if [ "$change_pip_repos" = "y" ]; then
    mkdir -p ~/.pip
    cat <<EOF > ~/.pip/pip.conf
[global]
timeout = 6000
index-url = https://mirrors.aliyun.com/pypi/simple/
trusted-host = mirrors.aliyun.com
EOF
fi

mkdir -p /root/install

# 安装 mysql8.0
if [ "$install_mysql" = "y" ]; then
    apt install -y mysql-server
    chown -R mysql:mysql /var/lib/mysql/ || true
    systemctl start mysql || true
    systemctl enable mysql || true
    echo "[INFO] MySQL 已安装。Ubuntu 下 root 默认使用 auth_socket 认证，可用 sudo mysql 登录后自行设置密码"
fi

# 安装 docker
if [ "$install_docker" = "y" ]; then
    apt remove -y docker docker-common docker-selinux docker-engine || true
    apt-get install -y apt-transport-https ca-certificates curl gnupg lsb-release
    curl -fsSL https://mirrors.aliyun.com/docker-ce/linux/ubuntu/gpg | gpg --dearmor -o /usr/share/keyrings/docker-archive-keyring.gpg
    # 按服务器实际架构写入源，兼容 amd64 / arm64
    ARCH=$(dpkg --print-architecture)
    echo "deb [arch=${ARCH} signed-by=/usr/share/keyrings/docker-archive-keyring.gpg] https://mirrors.aliyun.com/docker-ce/linux/ubuntu $(lsb_release -cs) stable" | tee /etc/apt/sources.list.d/docker.list > /dev/null
    apt-get update
    apt-get install -y docker-ce docker-ce-cli containerd.io
    mkdir -p /etc/docker
    cat <<EOF > /etc/docker/daemon.json
{
    "registry-mirrors": [
        "https://docker.m.daocloud.io",
        "https://noohub.ru",
        "https://huecker.io",
        "https://dockerhub.timeweb.cloud"
    ]
}
EOF
    systemctl start docker || true
    systemctl enable docker || true
fi

# 安装 speedtest (先下载脚本再执行，避免直接管道执行远程脚本)
if [ "$install_speedtest" = "y" ]; then
    curl -fsSL https://packagecloud.io/install/repositories/ookla/speedtest-cli/script.deb.sh -o /tmp/speedtest-install.sh
    bash /tmp/speedtest-install.sh
    apt install -y speedtest
fi

# 安装 mypubkey
if [ "$install_mypubkey" = "y" ]; then
    mkdir -p ~/.ssh
    chmod 700 ~/.ssh
    cat <<EOF > ~/.ssh/authorized_keys
ssh-rsa AAAAB3NzaC1yc2EAAAADAQABAAACAQDejWjdBC0er7W4OiWZz/MzJSwHvRhE8BsWDXvpEcCEhNrjCRpSOJgTAoyvCqBb+MuK3P/+10FgFJ/SdHtzuklAdGIAgkm5wyeeXSBMoOejv/h86EockGybg5SuXbAfQBaE02gjqipPqfetu4wNZpj7CTkkNhj5xzgE4Qkx6iAiVIIjIBA+231SuC1JHK8jpFZzOYz1Nkt/21ogyaym3qeGlqx/VlUPIVqvUp0SKcAc5xt/lKlYohBAcehfZoeXE++rrzBN8ff9EqF1lS/cMLJajw7MQaCSVkWxvBlGF6S13YuP96OTbpoA9HhHmloT/dYF5pIZVS1dl4VhINTW7VX4hCCr3307KMeb0yXrNUYuTsFvjkuNSoVKhhvP6L7x65Zy+GeHlbCbTlHYvbkIdiOTGCex2ezxvF9ikoJF8ZHYmxiC2kSPh4pHkDl9dEIKX6RiYtAGoTPw+N8+1wTsAzCn4pADfeSvBIW+Febx8TUvTlT+zdOzIppqBMwccuS7BKTfhZxaUt92qwMWWTH3IPXlcprPsT/Xul5eMVL4a851pClS7RIJSix/s8fnHs0sZjQMoQNkBQTVCeCouk176jtlwSFiSOJNo3sD8XySW6G6sDkJMP62bpUsMjVtCv1GzTJNwgIjNZkyuDfpu1cjHmVjgf8TIyLHCxs7GC4/VhdE4Q== 20202131034@m.scnu.edu.cn
EOF
    chmod 600 ~/.ssh/authorized_keys
    echo "[INFO] 公钥已写入 ~/.ssh/authorized_keys"
fi

# 安装 frp_server (自动下载安装 frps 二进制)
if [ "$install_frp_server" = "y" ]; then
    FRP_VERSION="0.70.1"
    ARCH=$(dpkg --print-architecture)
    FRP_TARBALL="frp_${FRP_VERSION}_linux_${ARCH}.tar.gz"
    mkdir -p /root/install/frp
    curl -fsSL "https://github.com/fatedier/frp/releases/download/v${FRP_VERSION}/${FRP_TARBALL}" -o "/tmp/${FRP_TARBALL}"
    tar -xzf "/tmp/${FRP_TARBALL}" -C /tmp
    cp "/tmp/frp_${FRP_VERSION}_linux_${ARCH}/frps" /root/install/frp/frps
    cp "/tmp/frp_${FRP_VERSION}_linux_${ARCH}/frps.toml" /root/install/frp/frps.toml
    chmod +x /root/install/frp/frps
    rm -rf "/tmp/frp_${FRP_VERSION}_linux_${ARCH}" "/tmp/${FRP_TARBALL}"
    cat <<EOF > /etc/systemd/system/frps.service
[Unit]
Description=frp server
After=network.target syslog.target
Wants=network.target

[Service]
Type=simple
ExecStart=/root/install/frp/frps -c /root/install/frp/frps.toml
Restart=on-failure

[Install]
WantedBy=multi-user.target
EOF
    systemctl daemon-reload
    systemctl enable --now frps || true
    echo "[INFO] frp server v${FRP_VERSION} 已安装并启动，配置文件: /root/install/frp/frps.toml (默认端口 7000)"
    echo "[INFO] 修改配置后执行: systemctl restart frps"
fi

# 安装 oh-my-zsh
if [ "$oh_my_zsh" = "y" ]; then
    apt -y install zsh
    chsh -s /bin/zsh || true
    mkdir -p ~/install
    cd ~/install
    # RUNZSH=no 跳过 oh-my-zsh 安装脚本的交互确认，取代不可靠的 heredoc 喂入
    RUNZSH=no sh -c "$(wget -qO- https://raw.githubusercontent.com/ohmyzsh/ohmyzsh/master/tools/install.sh)" || true
    git clone --depth=1 https://github.com/romkatv/powerlevel10k.git ${ZSH_CUSTOM:-$HOME/.oh-my-zsh/custom}/themes/powerlevel10k || true
    sed -i 's|ZSH_THEME="robbyrussell"|ZSH_THEME="powerlevel10k/powerlevel10k"|g' ~/.zshrc || true
    # p10k configure 为高度交互式向导，SSH 非交互终端下管道输入不可靠，改为登录后手动执行
    echo "[INFO] oh-my-zsh + powerlevel10k 已安装，请重新登录后执行: p10k configure"
    echo "[INFO] 推荐直接依次输入(每项后回车): ynn12122111n1y"
    echo "[INFO] 若提示顺序不符，按语义选择: 图标 y，lean(1)，Dark(2)，完整路径 n，单行(2)，Disconnected(1)，No frame(1)，Transient No，Instant Quiet(2)"
fi

echo "[DONE] 初始化完成"
