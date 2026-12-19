# Task 00：初始化仓库与基础文件

> 前后端共用。后续所有任务都依赖本任务产出的目录结构与本地服务。

**Files:**
- Create: `.gitignore`, `README.md`, `docker-compose.yml`, `.env.example`

**Interfaces:**
- Produces: 本地 MySQL(`localhost:3306/chat`) 与 Redis(`localhost:6379/0`)，以及仓库根结构。

## 全局约束

- 不得在本任务里安装 Python/Node 依赖，只建基础设施文件。
- `.env.example` 中的键名必须与后端 `Settings` 字段一一对应，不得改名。
- Git 规则见 `CLAUDE.md` 第二章：main 上只允许本 task 的一次初始提交，之后所有 step 在 `feature/初始化仓库与基础配置` 分支；每 step 一次提交（`chore(初始化仓库与基础配置):step <N> - <做了什么>`）；task 结束等用户确认后合并到 dev。
- **特殊说明**：Step 2–5 只写文件、不单独提交（它们必须与 Step 6 的首次提交合并，否则 main 上会出现多次提交）。这是本 task 唯一允许「多个 step 合一次提交」的地方，理由写在 Step 6。

- [x] **Step 1: 初始化 git，默认分支为 main**

```bash
cd /d/study/six/learnClaudeCode/DeepseekProject1
git init -b main
```

此时仓库为空，还没有任何提交，工作区只有已有的 `docs/` 与 `CLAUDE.md`。

- [x] **Step 2: 写 `.gitignore`**

覆盖：`node_modules/`、`dist/`、`__pycache__/`、`.venv/`、`.env`、`*.pyc`、`.pytest_cache/`、`.DS_Store`。

- [x] **Step 3: 写 `docker-compose.yml`**

```yaml
services:
  mysql:
    image: mysql:8.4
    environment:
      MYSQL_DATABASE: chat
      MYSQL_USER: app
      MYSQL_PASSWORD: app
      MYSQL_ROOT_PASSWORD: root
    command: --character-set-server=utf8mb4 --collation-server=utf8mb4_unicode_ci
    ports: ["3306:3306"]
    volumes: ["mysql_data:/var/lib/mysql"]
    healthcheck:
      test: ["CMD", "mysqladmin", "ping", "-h", "localhost", "-uroot", "-proot"]
      interval: 5s
      timeout: 5s
      retries: 20
  redis:
    image: redis:7.4
    ports: ["6379:6379"]
volumes:
  mysql_data:
```

- [x] **Step 4: 写 `.env.example`**

```
DEEPSEEK_API_KEY=
DEEPSEEK_BASE_URL=https://api.deepseek.com
DATABASE_URL=mysql+asyncmy://app:app@localhost:3306/chat
TEST_DATABASE_URL=mysql+asyncmy://root:root@localhost:3306/chat_test
REDIS_URL=redis://localhost:6379/0
APP_ORIGIN=http://localhost:5173
DAILY_LIMIT_FLASH=80
DAILY_LIMIT_PRO=50
DAILY_LIMIT_SEARCH=30
DAILY_INVITE_LIMIT=3
JWT_SECRET=change-me-in-production-32-bytes
JWT_TTL_SECONDS=604800
ALLOWED_MODELS=deepseek-flash,deepseek-v4-pro
```

- [x] **Step 5: 写最小 `README.md`**（占位，Task 14 补全）

只需标题、一句项目说明、以及「详细启动步骤见 Task 14 完成后补全」。

- [x] **Step 6: main 上的唯一一次初始提交，然后建 dev 与 feature 分支**

Step 2–5 的文件一起提交，并把已有的 `docs/` 与 `CLAUDE.md` 一并纳入（它们是开工前就存在的规范文档，同属仓库初始内容）。

```bash
git add .gitignore README.md docker-compose.yml .env.example docs/ CLAUDE.md
git commit -m "chore(初始化仓库与基础配置):step 6 - 初始化仓库与规范文档"
git branch dev
git checkout dev
git checkout -b "feature/初始化仓库与基础配置"
```

> 为什么把 Step 2–5 合并进 Step 6：main 只允许一次初始提交，而空仓库无法先提交再写文件。这是规则里唯一例外，已在本文件全局约束中声明。

- [x] **Step 7: 起服务并验证（在 feature 分支）**

Run: `docker compose up -d && docker compose ps`
Expected: mysql 与 redis 均为 `running`，mysql 为 `healthy`。

提交：

```bash
git add docker-compose.yml
git commit -m "chore(初始化仓库与基础配置):step 7 - 启动 mysql 与 redis 并验证健康状态"
```

（若 Step 7 未改动文件，用 `git commit --allow-empty -m "..."` 保留 one-step-one-commit 的可追溯性。）

- [x] **Step 8: 建测试库（在 feature 分支）**

```bash
docker compose exec mysql mysql -uroot -proot -e "CREATE DATABASE IF NOT EXISTS chat_test CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;"
```

Expected: 命令返回 0；可再执行 `SHOW DATABASES;` 看到 `chat_test`。

提交：

```bash
git commit --allow-empty -m "chore(初始化仓库与基础配置):step 8 - 创建测试库 chat_test"
```

- [ ] **Step 9: 停下来等用户确认**

按 `CLAUDE.md` 1.3 输出 Task 00 总结（分支、提交、改动文件、做了什么、验证输出、一致性自查、待确认项），等待确认后再 `merge --no-ff` 到 dev。
