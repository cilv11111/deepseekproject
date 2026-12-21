# 构建上下文是仓库根目录（需要 deploy/nginx.conf）。
# 构建：docker build -f frontend/Dockerfile -t <tag> .

FROM node:22-slim AS builder
WORKDIR /app

# 先装依赖，代码改动不破坏缓存层
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci

COPY frontend/ ./
RUN npm run build

FROM nginx:alpine

COPY --from=builder /app/dist /usr/share/nginx/html
# nginx.conf 的唯一事实来源在 deploy/，直接拷入，不留副本
COPY deploy/nginx.conf /etc/nginx/conf.d/default.conf

EXPOSE 80
