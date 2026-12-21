#!/usr/bin/env bash
# 本地端到端验证生产 compose。
#
# 前置：
#   1. deploy/.env 已从 .env.production.example 复制并填好真实值
#      （尤其 DEEPSEEK_API_KEY —— 最后一步的 SSE 验证需要它）
#   2. ACR_REGISTRY=local / ACR_NAMESPACE=ai-chat / IMAGE_TAG=latest
#
# 用法：在仓库根目录执行  bash deploy/verify-local.sh
set -euo pipefail

cd "$(dirname "$0")/.."   # 仓库根
ROOT="$(pwd)"
DEPLOY="$ROOT/deploy"

echo "== 1. 构建镜像并打本地标签 =="
docker build -t local/ai-chat/backend:latest ./backend
docker build -f frontend/Dockerfile -t local/ai-chat/frontend:latest .

echo "== 2. 起服务 =="
cd "$DEPLOY"
docker compose up -d
until docker compose ps --format '{{.Service}} {{.Status}}' | grep -q "mysql.*healthy"; do
  sleep 2
done

echo "== 3. 健康与页面 =="
curl -sf -o /dev/null -w "index:%{http_code}\n" http://localhost/
curl -sf http://localhost/api/health; echo

echo "== 4. SPA fallback（应为 200 而非 404）=="
for p in /invites /register /login; do
  curl -s -o /dev/null -w "$p:%{http_code}\n" "http://localhost$p"
done

echo "== 5. Origin 校验（错误 Origin 应 403，正确 Origin 应 401）=="
curl -s -o /dev/null -w "wrong-origin:%{http_code}\n" -X POST http://localhost/api/auth/login \
  -H "Origin: http://wrong" -H "Content-Type: application/json" \
  -d '{"email":"a@b.c","password":"12345678"}'
curl -s -o /dev/null -w "good-origin:%{http_code}\n" -X POST http://localhost/api/auth/login \
  -H "Origin: http://localhost" -H "Content-Type: application/json" \
  -d '{"email":"a@b.c","password":"12345678"}'

echo "== 6. 迁移（可重复执行）=="
docker compose run --rm backend alembic upgrade head
docker compose run --rm backend alembic upgrade head

echo "== 7. SSE 分块到达（时间戳应递增）=="
CODE=$(docker compose exec -T backend python -m app.cli create-invite --note verify 2>/dev/null | tail -1 | tr -d '\r')
cat > /tmp/verify_reg.json <<EOF
{"email":"verify@example.com","password":"password123","display_name":"验证","invite_code":"$CODE"}
EOF
curl -s -c /tmp/vc.txt -X POST http://localhost/api/auth/register \
  -H "Origin: http://localhost" -H "Content-Type: application/json" \
  --data-binary @/tmp/verify_reg.json -o /dev/null
CID=$(curl -s -b /tmp/vc.txt -X POST http://localhost/api/conversations \
  -H "Origin: http://localhost" | python -c "import sys,json;print(json.load(sys.stdin)['id'])")
curl -sN -b /tmp/vc.txt -X POST "http://localhost/api/conversations/$CID/messages" \
  -H "Origin: http://localhost" -H "Content-Type: application/json" \
  -d '{"content":"请用 20 字介绍异步编程","model":"deepseek-flash","web_search":false}' \
  | while IFS= read -r line; do [ -n "$line" ] && printf "%s %s\n" "$(date +%S.%N)" "$line"; done | head -8

echo "== 8. 内存（合计应 < 1.3 GiB）=="
docker stats --no-stream --format "table {{.Name}}\t{{.MemUsage}}" | grep -E "NAME|deploy-"

echo "== 完成。清理：cd deploy && docker compose down -v =="
