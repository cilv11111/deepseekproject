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

## Review Focus 对应测试

- 第 81/51/31 次 → `ok=False`
- `pro + web_search` → 两本各 +1
- `search` 满而 `pro` 未满 → 回滚，`pro` 计数不增加
- 跨北京时间 00:00 → 归零

- [ ] **Step 1: 写失败测试 `tests/test_quota.py`**

```python
from datetime import datetime, timezone, timedelta
from app.services.quota import consume, snapshot

NOW = datetime(2026, 12, 19, 4, 0, tzinfo=timezone.utc)  # 北京 12:00

async def test_flash_limit_80(redis):
    for i in range(80):
        r = await consume(redis, 1, "deepseek-flash", False, NOW)
        assert r.ok
    r = await consume(redis, 1, "deepseek-flash", False, NOW)
    assert not r.ok and r.exhausted == "flash"

async def test_pro_and_search_are_independent(redis):
    r = await consume(redis, 1, "deepseek-v4-pro", True, NOW)
    assert r.ok
    assert r.snapshot["pro"]["used"] == 1
    assert r.snapshot["search"]["used"] == 1

async def test_search_full_rolls_back_pro(redis):
    for _ in range(30):
        await consume(redis, 1, "deepseek-flash", True, NOW)   # 30 次联网（flash 也各 +1）
    before = await snapshot(redis, 1, NOW)
    r = await consume(redis, 1, "deepseek-v4-pro", True, NOW)
    after = await snapshot(redis, 1, NOW)
    assert not r.ok and r.exhausted == "search"
    assert after["pro"]["used"] == before["pro"]["used"]        # 未被扣

async def test_day_rollover_resets(redis):
    await consume(redis, 1, "deepseek-flash", False, NOW)
    tomorrow = NOW + timedelta(days=1)
    s = await snapshot(redis, 1, tomorrow)
    assert s["flash"]["used"] == 0
```

- [ ] **Step 2: 运行，确认失败**

Run: `pytest tests/test_quota.py -v`
Expected: FAIL（导入失败）

- [ ] **Step 3: 实现**

日期：`now_utc.astimezone(ZoneInfo("Asia/Shanghai")).date()`，键用 `str(date)`。
TTL：`(next_midnight_beijing(now_utc) - now_utc).total_seconds() + 60`，取整。

Lua 脚本（`redis.eval(script, len(keys), *keys, *args)`）：

```
-- KEYS: 本次要扣的键（顺序与 ARGV 的 limits 对应）
-- ARGV[1..n]: 对应上限；ARGV[n+1]: ttl 秒
local n = #KEYS
for i = 1, n do
  local v = redis.call('INCR', KEYS[i])
  if v == 1 then redis.call('EXPIRE', KEYS[i], tonumber(ARGV[n + 1])) end
  if v > tonumber(ARGV[i]) then
    for j = 1, n do redis.call('DECR', KEYS[j]) end
    return {i}          -- 第 i 个超限
  end
end
return {0}
```

Python 侧：
- `books = ["pro"] if model == "deepseek-v4-pro" else ["flash"]`，`web_search` 时追加 `"search"`。
- `keys = [f"quota:{user_id}:{day}:{b}" for b in books]`，`limits = [limit_of(b) for b in books]`。
- 返回 `[i]` 且 `i > 0` → `exhausted = books[i-1]`，`ok=False`；否则 `ok=True`。
- 无论成败，最后调 `snapshot(...)` 组装三本读数。

- [ ] **Step 4: 写 `routers/quota.py`**

`GET /api/quota` 用 `get_current_user` + `redis` 依赖（`request.app.state.redis` 或独立依赖），返回 `await snapshot(...)`。挂到 `main.py`。

- [ ] **Step 5: 运行通过**

Run: `pytest tests/test_quota.py -v`
Expected: PASS。

- [ ] **Step 6: 提交**

```bash
git add backend/app/services/quota.py backend/app/routers/quota.py backend/tests/test_quota.py
git commit -m "feat(backend): redis lua quota with atomic rollback"
```
