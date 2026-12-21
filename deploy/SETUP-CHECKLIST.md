# 阿里云首次部署 前置清单

全部完成后才能执行 `bootstrap.sh`。每项都写明「在哪操作、填什么」。

## 1. 记下公网 IP

阿里云控制台 → ECS → 实例列表 → 点开你的实例 → 「配置信息」里的**公网 IP**。

**不需要绑定 EIP**：后端的 Origin 守卫已改为同 Host 比对，IP 变化后非 GET 请求会自动适配，不需要改配置。

把 IP 记下来：`________________`（实例重启后可能需要重新确认）

## 2. 安全组

阿里云控制台 → ECS → 实例详情 → 「安全组」→ 配置规则 → 入方向。

| 端口 | 授权对象 | 说明 |
|---|---|---|
| 22 | 你的公网 IP/32（或 0.0.0.0/0） | SSH |
| 80 | 0.0.0.0/0 | 应用访问 |

**不要**开放 3306、6379、8000。

出方向：默认全放行即可（需要能访问 `api.deepseek.com:443` 与 ACR 镜像域名 `:443`）。

## 3. 创建 ACR 个人版

阿里云控制台 → 容器镜像服务 → 实例列表 → 创建**个人版**实例。

- 地域选**华北2（北京）**（与 ECS 同地域）
- 创建命名空间，例如 `ai-chat`
- 在该命名空间下创建两个仓库：`backend`、`frontend`（类型选「私有」）
- 在「访问凭证」页设置 Registry 登录密码，记下：
  - **实例专属域名**（形如 `crpi-xxxxxxxx.cn-beijing.personal.cr.aliyuncs.com`）：
    在「访问凭证」页的登录命令里能看到，**不是** `registry.cn-beijing.aliyuncs.com`：`________________`
  - 用户名：`________________`
  - 密码：`________________`

## 4. 准备 `.env` 并上传

本地：

```bash
cd deploy
cp .env.production.example .env
# 编辑 .env，逐项替换 <...>
```

需要替换的：
| 变量 | 值 |
|---|---|
| `ACR_NAMESPACE` | 第 3 步的命名空间（如 `ai-chat`） |
| `DEEPSEEK_API_KEY` | 你的真实 key |
| `DATABASE_URL` | `mysql+asyncmy://app:<MYSQL_PASSWORD>@mysql:3306/chat` |
| `MYSQL_ROOT_PASSWORD` | 强随机密码 |
| `MYSQL_PASSWORD` | 强随机密码，与 DATABASE_URL 中一致 |
| `APP_ORIGIN` | **留空**（同 Host 比对已生效，不需要填） |
| `JWT_SECRET` | `openssl rand -hex 32` 的输出 |
| `IMAGE_TAG` | `latest` |

上传到服务器：

```bash
ssh root@<公网IP> 'mkdir -p /opt/ai-chat/mysql'
scp -r deploy/docker-compose.yml deploy/bootstrap.sh deploy/rollback.sh deploy/mysql root@<公网IP>:/opt/ai-chat/
scp deploy/.env root@<公网IP>:/opt/ai-chat/.env
ssh root@<公网IP> 'chmod 600 /opt/ai-chat/.env'
```

## 5. 配置 GitHub Secrets

仓库页面 → Settings → Secrets and variables → Actions → New repository secret。共 7 个：

| 名称 | 值 |
|---|---|
| `ACR_REGISTRY` | 实例专属域名，如 `crpi-js7pol7g4catmfqi.cn-beijing.personal.cr.aliyuncs.com` |
| `ACR_NAMESPACE` | 命名空间 |
| `ACR_USERNAME` | ACR 用户名 |
| `ACR_PASSWORD` | ACR 密码 |
| `ECS_HOST` | 公网 IP |
| `ECS_USER` | `root` |
| `ECS_SSH_KEY` | 用于登录 ECS 的私钥全文（含 `-----BEGIN ...-----`） |

## 6. 验证 SSH

本地执行：`ssh root@<公网IP>` 能登进去。不能的话先排查安全组第 2 步与密钥。

## 7. 首次部署的顺序（重要）

ACR 里还没有镜像时，`bootstrap.sh` 拉不到镜像。正确的首次顺序是：

**7a. 先在服务器装好环境**（拉不到镜像会停下，这是预期的）：

```bash
ssh root@<公网IP>
cd /opt/ai-chat
bash bootstrap.sh     # 首次会以「拉取镜像失败」退出，退出码 3
```

**7b. 在 GitHub 构建并推送镜像**：
仓库 → Actions → deploy → Run workflow → tag 填 `latest` → 等待成功。
这一步会把 backend / frontend 推送到 ACR。

**7c. 回到服务器，重跑 bootstrap**：

```bash
ssh root@<公网IP>
cd /opt/ai-chat
bash bootstrap.sh     # 这次会拉取成功并启动
```

看到「部署完成。访问地址：http://...」即可。

> 之后每次更新代码，只需在 GitHub 再 Run workflow 一次，无需在服务器做任何事。

## 8. 首次注册

生成第一个邀请码：

```bash
ssh root@<公网IP> 'cd /opt/ai-chat && docker compose exec backend python -m app.cli create-invite --note 首次'
```
