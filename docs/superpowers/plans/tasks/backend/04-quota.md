# Task 04：额度服务（Redis Lua 原子扣减）

**Files:**
- Create: `backend/app/services/quota.py`, `backend/app/routers/quota.py`
- Modify: `backend/app/main.py`
- Test: `backend/tests/test_quota.py`

**Interfaces:**
- Produces:
  - `class QuotaResult(NamedTuple)`: `ok: bool`、`exhausted: str | None`、`snapshot: dict[str, dict[str, int]]`
  - `async def consume(redis, user_id: int, model: str, web_search: bool, now_utc: datetime) -> QuotaResult`
  - `async def snapshot(redis, user_id: int, now_utc: datetime) -> dict[str, dict[str, int]]`
  - `GET /api/quota` → `{"flash": {"limit","used","remaining"}, "pro": {...}, "search": {...}}`

## 全局约束

- 键：`quota:{user_id}:{YYYY-MM-DD}:{book}`，`book ∈ {flash, pro, search}`，日期按 `Asia/Shanghai`。
- TTL：到北京次日 00:00 的剩余秒数 **+ 60 秒**余量；仅在该键首次 `INCR`（值为 1）时设置 `EXPIRE`。
- 上限来自 `settings.daily_limit_flash/pro/search`。
- 触发规则：`model == "deepseek-v4-pro"` 扣 `pro`，`model == "deepseek-flash"` 扣 `flash`；`web_search=True` 额外扣 `search`。两者独立，**互不抵扣**。
- 任一超限：把本次已 `INCR` 的全部 `DECR` 回滚，`ok=False`，`exhausted` 为超限的 book 名。
- `snapshot` 只读，不建键：不存在的键按 `used=0`。
- **Lua 回滚范围必须是 `1..i`，不是 `1..n`**：原计划的 `for j = 1, n do DECR` 会把尚未 `INCR` 的后续键减成 **-1**。已修正并加测试 `test_rollback_does_not_create_negative_counters` 守住。
- **Redis 接线归属本任务**：`deps.py` 提供 `get_redis` / `init_redis` / `close_redis`，`main.py` 用 `lifespan` 挂载；`app.state.redis` 供依赖读取，测试通过 `app.dependency_overrides[get_redis]` 注入。

## Review Focus 对应测试

- 第 81/51/31 次 → `ok=False`（`test_flash_limit_80` / `test_pro_limit_50` / `test_search_limit_30`）
- `pro + web_search` → 两本各 +1（`test_pro_and_search_are_independent`）
- `search` 满而 `pro` 未满 → 回滚，`pro` 计数不增加（`test_search_full_rolls_back_pro`，反向 `test_pro_full_rolls_back_search`）
- 跨北京时间 00:00 → 归零（`test_day_rollover_resets` / `test_beijing_day_boundary`）

- [x] **Step 1: 写失败测试 `tests/test_quota.py`**

实测 15 个测试，覆盖：三本各自上限、两本独立性、双向回滚、回滚不产生负数、跨日归零、北京午夜边界、`snapshot` 不建键、用户隔离、TTL 区间、`GET /api/quota` 返回形状与消耗反映、未登录 401。

- [x] **Step 2: 运行，确认失败**

Run: `pytest tests/test_quota.py -v`
Expected: FAIL（`ImportError: cannot import name 'get_redis' from 'app.deps'`）—— 实测通过。

- [x] **Step 3: 实现 `app/services/quota.py`**

日期：`now_utc.astimezone(ZoneInfo("Asia/Shanghai")).date()`，键用 `str(date)`。
TTL：`(end_of_today_beijing(now_utc) - now_utc).total_seconds() + 60`，`math.ceil` 取整（复用 Task 02 的 `end_of_today_beijing`）。

Lua 脚本（`redis.eval(script, len(keys), *keys, *limits, ttl)`）：

```
local n = #KEYS
local ttl = tonumber(ARGV[n + 1])
for i = 1, n do
  local v = redis.call('INCR', KEYS[i])
  if v == 1 then
    redis.call('EXPIRE', KEYS[i], ttl)
  end
  if v > tonumber(ARGV[i]) then
    for j = 1, i do          -- 关键：只回滚已 INCR 的部分
      redis.call('DECR', KEYS[j])
    end
    return {i}
  end
end
return {0}
```

Python 侧：
- `books_for(model, web_search)` → `[pro or flash] (+ [search])`
- 返回 `[i]` 且 `i > 0` → `exhausted = books[i-1]`，`ok=False`
- 无论成败，最后 `snapshot(...)` 组装三本读数
- 导出 `QuotaResult`、`BOOK_FLASH/PRO/SEARCH`、`limit_of`、`books_for`，供 Task 06 复用

- [x] **Step 4: 写 `routers/quota.py`**

`GET /api/quota` 用 `get_current_user` + `get_redis`，返回 `await snapshot(redis, user.id, now)`。`main.py` 挂 `quota.router`，并用 `lifespan` 初始化/关闭 Redis。

- [x] **Step 5: 运行通过**

Run: `pytest tests/test_quota.py -v`
Expected: PASS —— 实测 `15 passed in 1.29s`；全量 `54 passed in 3.69s`。

- [x] **Step 6: 提交**

```bash
git add backend/app backend/tests
git commit -m "feat(每日额度限制):step 3 - 实现 Redis Lua 三本额度原子扣减与查询接口"
```
