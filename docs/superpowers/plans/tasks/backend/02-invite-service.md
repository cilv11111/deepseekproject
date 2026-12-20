# Task 02：邀请码服务

**Files:**
- Create: `backend/app/services/invites.py`
- Test: `backend/tests/test_invites.py`

**Interfaces:**
- Consumes: `app.models.InviteCode`（Task 01）
- Produces:
  - `async def generate_code(session: AsyncSession, created_by: int | None, note: str | None = None) -> InviteCode`
  - `async def consume_code(session: AsyncSession, code: str, user_id: int) -> InviteCode`，失败抛 `ValueError("邀请码无效或已被使用")`；成功时写入 `used_by=user_id`、`used_at=now`，**且不 commit**（由调用方提交事务）
  - `async def count_today_by_creator(session: AsyncSession, user_id: int, now_utc: datetime) -> int`
  - `CODE_ALPHABET: str`（去掉 `O 0 I 1` 的大写字母数字）

## 全局约束

- 生成码长度固定 **12** 位。
- `consume_code` 必须用 `SELECT ... FOR UPDATE`，同一码并发只有一方成功。
- 跨日判断以 `Asia/Shanghai` 当日 00:00 换算成 UTC 为下界。
- 本任务不涉及 HTTP，不写路由。
- **时区依赖**：Windows 上 `zoneinfo.ZoneInfo("Asia/Shanghai")` 需要 `tzdata` 包（已加入 `pyproject.toml` 依赖），否则报 `ZoneInfoNotFoundError`。
- **重试不得用 `session.rollback()`**：`generate_code` 的码冲突重试必须用 `begin_nested()`（SAVEPOINT），否则会把调用方未提交的事务整个回滚 —— Task 03 的「同事务内建用户 + 消耗码」会被破坏。
- **测试数据必须用真实用户 id**：`invite_codes.created_by` / `used_by` 都有指向 `users.id` 的外键，测试里写 `created_by=1` 这类裸数字会触发 1452 外键错误。先建用户再取 `.id`。

- [x] **Step 1: 写失败测试 `tests/test_invites.py`**

```python
import pytest
from datetime import datetime, timedelta, timezone
from app.models import InviteCode, User
from app.services.invites import generate_code, consume_code, count_today_by_creator

async def test_generate_code_length_and_creator(session):
    c = await generate_code(session, None, "给小王")
    await session.commit()
    assert len(c.code) == 12 and c.created_by is None and c.note == "给小王"

async def test_consume_code_twice_fails(session):
    u1 = User(email="a@b.c", password_hash="x", display_name="A")
    u2 = User(email="d@e.f", password_hash="x", display_name="B")
    session.add_all([u1, u2]); await session.commit()
    c = await generate_code(session, None)
    await session.commit()
    await consume_code(session, c.code, u1.id)
    await session.commit()
    with pytest.raises(ValueError, match="已被使用"):
        await consume_code(session, c.code, u2.id)

async def test_consume_unknown_code_fails(session):
    with pytest.raises(ValueError, match="无效"):
        await consume_code(session, "NOT-A-CODE", 1)
```

（实际实现扩展为 10 个测试，见 `tests/test_invites.py`：另覆盖 `created_by` 透传、字母表不含易混字符、`used_by`/`used_at` 写入、`consume_code` 不自行提交、当日计数含/不含、北京时间午夜边界。）

- [x] **Step 2: 运行，确认失败**

Run: `pytest tests/test_invites.py -v`
Expected: FAIL（`ModuleNotFoundError: app.services.invites`）—— 实测通过。

- [x] **Step 3: 实现 `app/services/invites.py`**

- `CODE_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"`（**32 位**：24 个字母 + 8 个数字；原计划误写为 24 位，已修正）
- `generate_code`：`"".join(secrets.choice(CODE_ALPHABET) for _ in range(12))`，`created_at` 用 `datetime.now(timezone.utc)`；冲突重试最多 5 次，**用 `begin_nested()`（SAVEPOINT）** 而非 `session.rollback()`；`note` 原样存。
- `consume_code`：`select(InviteCode).where(InviteCode.code == code).with_for_update()`；无行或 `used_by is not None` 都抛同一句 `ValueError`；成功则写 `used_by = user_id`、`used_at = datetime.now(timezone.utc)`。函数内不 `commit`，原子性由调用方事务保证。
- `count_today_by_creator`：`begin_of_today_beijing(now_utc)` 转 UTC 后 `where(created_by == user_id, created_at >= begin)` 的 `count()`。
- 辅助：`begin_of_today_beijing(now_utc)`、`end_of_today_beijing(now_utc)`（后者供 Task 04 额度 TTL 复用）、`INVALID_CODE_MESSAGE`。

> Task 03 的注册流程顺序：先 `session.add(user)` + `await session.flush()` 拿到 `user.id` → `consume_code(session, code, user.id)` → 一次 `commit`。这样邀请码消耗与用户创建在同一事务里。

- [x] **Step 4: 运行通过**

Run: `pytest tests/test_invites.py -v`
Expected: `10 passed` —— 实测算得 `10 passed in 1.48s`；全量 `pytest -v` 为 `12 passed in 1.64s`。

- [x] **Step 5: 提交**

```bash
git add backend/app/services/invites.py backend/tests/test_invites.py backend/pyproject.toml
git commit -m "feat(邀请码服务):step 3 - 实现邀请码生成、原子消耗与每日计数"
```

> 实测拆为两条提交：实现与测试一条，`tzdata` 依赖一条（`b80cf54`）。
