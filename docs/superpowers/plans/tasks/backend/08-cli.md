# Task 08：管理 CLI

**Files:**
- Create: `backend/app/cli.py`
- Test: `backend/tests/test_cli.py`

**Interfaces:**
- Produces:
  - `python -m app.cli create-invite [--note TEXT] [--count N]`
  - `python -m app.cli list-invites`
  - `python -m app.cli usage-report [--day YYYY-MM-DD | --from YYYY-MM-DD --to YYYY-MM-DD]`
  - 可测试纯函数：`async def usage_summary(session, day_from: date, day_to: date) -> list[dict]`

`usage_summary` 每项形状：

```python
{
  "user_id": 1, "display_name": "小王", "model": "deepseek-flash",
  "requests": 12, "prompt_tokens": 3000, "completion_tokens": 800,
  "search_count": 2, "no_usage_count": 1,
  "est_cost_cny": 0.0123,
}
```

## 全局约束

- CLI 不做身份校验（能执行命令即可）。
- `create-invite` 生成的码 `created_by = NULL`（管理员来源）。
- 成本估算用常量表，输出标注「约」：

```python
PRICE = {  # 元 / 百万 tokens（按空闲时段价估算）
  "deepseek-flash":  {"input": 1.0, "output": 4.0},
  "deepseek-v4-pro": {"input": 4.5, "output": 13.5},
}
SEARCH_PRICE_PER_1000 = 5.0
```

`est_cost_cny = prompt_tokens/1e6*input + completion_tokens/1e6*output + search_count/1000*5`（token 为 None 的行不计 token 部分，但 `no_usage_count` 加一）。

- `no_usage_count` 统计 `prompt_tokens IS NULL` 的行数。
- 日期按 `usage_events.day` 直接过滤（该列已是北京时间自然日）。
- 输出表格为纯文本，每行一 `(用户, 模型)`。

- [ ] **Step 1: 写失败测试 `tests/test_cli.py`**

```python
async def test_usage_summary_groups(session):
    # 插入 3 行：u1/flash 两行（其中一行 token 全 None），u1/pro 一行
    rows = await usage_summary(session, date(2026,12,19), date(2026,12,19))
    flash = next(r for r in rows if r["user_id"] == 1 and r["model"] == "deepseek-flash")
    assert flash["requests"] == 2 and flash["no_usage_count"] == 1

async def test_usage_summary_date_filter(session):
    # 插入 day=2026-12-18 与 2026-12-19 各行，只查 19 号 → 仅 19 号的行

async def test_est_cost_calculation():
    # 直接对 usage_summary 里的 est_cost_cny 断言：prompt=1_000_000, completion=0, search=0,
    # flash → 1.0
```

- [ ] **Step 2: 运行，确认失败**

Run: `pytest tests/test_cli.py -v`
Expected: FAIL（导入失败）。

- [ ] **Step 3: 实现**

`usage_summary` 用 `select(UsageEvent.user_id, User.display_name, UsageEvent.model, func.count(...), func.sum(...))` 分组，`day` 范围过滤；Python 侧组装 dict 并算成本。

`cli.py`：`argparse` 子命令；`main()` 里 `asyncio.run(...)`，打开 `SessionLocal()`。`create-invite` 调 `generate_code(session, None, note)` 循环 `count` 次。`list-invites` 输出 code/created_by/used_by。

- [ ] **Step 4: 运行通过**

Run: `pytest tests/test_cli.py -v`
Expected: PASS。

- [ ] **Step 5: 手动验证一次**

```bash
cd backend
python -m app.cli create-invite --note "首测" --count 1
python -m app.cli list-invites
```
Expected: 打印一个 12 位码，`list-invites` 能看到它。

- [ ] **Step 6: 提交**

```bash
git add backend/app/cli.py backend/tests/test_cli.py
git commit -m "feat(backend): admin cli for invites and usage report"
```
