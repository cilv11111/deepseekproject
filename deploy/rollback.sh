#!/usr/bin/env bash
# 回滚到指定镜像标签。手动 SSH 执行，不做成工作流（避免误触发）。
#
# 用法：cd /opt/ai-chat && bash rollback.sh <tag-or-sha>
set -euo pipefail

TAG="${1:?用法: ./rollback.sh <tag-or-sha>}"
cd /opt/ai-chat

[ -f .env ] || { echo "缺少 .env" >&2; exit 1; }

if grep -q '^IMAGE_TAG=' .env; then
    sed -i "s/^IMAGE_TAG=.*/IMAGE_TAG=${TAG}/" .env
else
    echo "IMAGE_TAG=${TAG}" >> .env
fi

echo "切换到标签 ${TAG}"
docker compose pull
docker compose up -d
docker compose ps
echo "回滚完成。当前标签：$(grep '^IMAGE_TAG=' .env)"
