#!/usr/bin/env bash
# 阿里云 ECS 一次性初始化。幂等：重复执行不会重复安装或破坏已有状态。
#
# 用法（在 ECS 上，root）：
#   cd /opt/ai-chat && bash bootstrap.sh
#
# 前置：/opt/ai-chat/.env 必须已由运维者手动 scp 放置（脚本不生成密钥）。
set -euo pipefail

log() { echo "[bootstrap] $*"; }
die() { echo "[bootstrap] 错误：$*" >&2; exit 1; }

# --- 1. 预检查 ---------------------------------------------------------------
[ "$(id -u)" -eq 0 ] || die "需要 root 权限"
command -v apt-get >/dev/null || die "需要 apt（Ubuntu）"
grep -qi ubuntu /etc/os-release || die "本脚本仅支持 Ubuntu"

if ss -lntp 2>/dev/null | grep -q ':80 '; then
    echo "[bootstrap] 错误：80 端口已被占用：" >&2
    ss -lntp | grep ':80 ' >&2
    die "请先停用占用 80 的服务（如系统自带 nginx/apache）"
fi

# --- 2. Docker ---------------------------------------------------------------
if command -v docker >/dev/null 2>&1; then
    log "Docker 已安装，跳过安装（$(docker --version)）"
else
    log "安装 Docker Engine 与 compose plugin"
    apt-get update
    apt-get install -y ca-certificates curl gnupg
    install -m 0755 -d /etc/apt/keyrings
    curl -fsSL https://download.docker.com/linux/ubuntu/gpg \
        | gpg --dearmor -o /etc/apt/keyrings/docker.gpg
    chmod a+r /etc/apt/keyrings/docker.gpg
    echo "deb [arch=$(dpkg --print-architecture) signed-by=/etc/apt/keyrings/docker.gpg] \
https://download.docker.com/linux/ubuntu $(. /etc/os-release && echo "$VERSION_CODENAME") stable" \
        > /etc/apt/sources.list.d/docker.list
    apt-get update
    apt-get install -y docker-ce docker-ce-cli containerd.io docker-compose-plugin
fi

docker compose version >/dev/null 2>&1 || die "docker compose plugin 不可用"

# --- 3. swap（2 GiB 内存下必需）---------------------------------------------
if swapon --show 2>/dev/null | grep -q '/swapfile'; then
    log "swap 已启用，跳过"
else
    log "创建 2 GiB swap"
    [ -f /swapfile ] || fallocate -l 2G /swapfile
    chmod 600 /swapfile
    mkswap /swapfile
    swapon /swapfile
    grep -qx '/swapfile none swap sw 0 0' /etc/fstab \
        || echo '/swapfile none swap sw 0 0' >> /etc/fstab
fi

# 数据库场景下默认 swappiness=60 过于激进
sysctl -w vm.swappiness=10 >/dev/null
grep -qx 'vm.swappiness=10' /etc/sysctl.conf || echo 'vm.swappiness=10' >> /etc/sysctl.conf

# --- 4. 部署目录 -------------------------------------------------------------
DEPLOY_DIR=/opt/ai-chat
mkdir -p "$DEPLOY_DIR"
cd "$DEPLOY_DIR"

for f in docker-compose.yml mysql/my.cnf; do
    [ -f "$f" ] || die "缺少 $DEPLOY_DIR/$f —— 请先把 deploy/ 目录内容 scp 到 $DEPLOY_DIR"
done

# --- 5. .env -----------------------------------------------------------------
[ -f .env ] || die "缺少 $DEPLOY_DIR/.env —— 请先手动放置（参考 .env.production.example），并 chmod 600"
chmod 600 .env

# --- 6. 起服务 ---------------------------------------------------------------
log "拉取镜像"
# ACR 里可能还没有镜像（首次部署尚未跑过 Actions）。此时不中止，
# 打印提示后继续，让运维者先点一次 workflow 再回来重跑本脚本。
if ! docker compose pull; then
    echo "[bootstrap] 警告：拉取镜像失败。如果这是首次部署，请先在 GitHub 执行一次 deploy 工作流，然后重跑本脚本。" >&2
    exit 3
fi
docker compose up -d

log "等待服务就绪"
for _ in $(seq 1 30); do
    if docker compose ps --format '{{.Service}} {{.Status}}' | grep -q 'mysql.*healthy'; then
        break
    fi
    sleep 2
done

# --- 7. 结果 -----------------------------------------------------------------
docker compose ps
PUBLIC_IP=$(curl -s --max-time 3 https://api.ipify.org || echo '<你的公网IP>')
log "部署完成。访问地址：http://${PUBLIC_IP}/"
log "首次注册需要邀请码，在服务器执行："
log "  cd ${DEPLOY_DIR} && docker compose exec backend python -m app.cli create-invite --note 首次"
log "提醒：APP_ORIGIN 必须等于 http://${PUBLIC_IP}，否则所有非 GET 请求会返回 403。"
