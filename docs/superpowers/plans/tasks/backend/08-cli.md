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
- **`list-invites` 必须支持 `--mine`**（spec 第十节明确写了）：只看用户自助生成的（`created_by IS NOT NULL`），不含管理员码。原计划漏了这一项，已补并加测试。
- 成本估算用常量表，输出标注「约」：

```python
PRICE = {  # 元 / 百万 tokens（按空闲时段价估算）
  "deepseek-flash":  {"input": 1.0, "output": 4.0},
  "deepseek-v4-pro": {"input": 4.5, "output": 13.5},
}
SEARCH_PRICE_PER_1000 = 5.0
```

`est_cost_cny = prompt_tokens/1e6*input + completion_tokens/1e6*output + search_count/1000*5`（token 为 None 的行不计 token 部分，但 `no_usage_count` 加一）。未知模型只计搜索成本。

- `no_usage_count` 统计 `prompt_tokens IS NULL` 的行数。
- 日期按 `usage_events.day` 直接过滤（该列已是北京时间自然日）。
- 输出表格为纯文本，每行一 `(用户, 模型)`。
- **`func.case` 是错的**：条件聚合要用 `from sqlalchemy import case` 的 `case((cond, 1), else_=0)`，包在 `func.sum(...)` 里。写 `func.case(...)` 会抛 `TypeError: Function.__init__() got an unexpected keyword argument 'else_'`。
- **查询逻辑抽成可测函数**：`list_invites_rows(session, mine_only)` 与 `usage_summary(...)` 都返回普通 dict 列表，`_cmd_*` 只负责打印。这样 CLI 的行为可在 pytest 里断言，不必起子进程。

- [x] **Step 1: 写失败测试 `tests/test_cli.py`**

实测 14 个测试（覆盖计划 3 个 + 空结果、跨用户分组、成本各分量、None token、未知模型、成本表完整性、管理员码无 creator、`--mine` 两种模式）。

- [x] **Step 2: 运行，确认失败**

Run: `pytest tests/test_cli.py -v`
Expected: FAIL（导入失败）—— 实测 `ModuleNotFoundError: No module named 'app.cli'`。

- [x] **Step 3: 实现**

`usage_summary` 用 `select(UsageEvent.user_id, User.display_name, UsageEvent.model, func.count(...), func.sum(...), func.sum(case(...)))` 分组，`day` 范围过滤；Python 侧组装 dict 并算成本。
`list_invites_rows(session, mine_only)` 返回 `[{code, creator, used_by, note}]`，`creator` 为「管理员」或用户昵称。
`cli.py`：`argparse` 子命令；`main()` 里 `asyncio.run(...)`，打开 `SessionLocal()`。

- [x] **Step 4: 运行通过**

Run: `pytest tests/test_cli.py -v`
Expected: PASS —— 实测 `14 passed in 1.21s`；全量 `122 passed in 8.80s`。

- [x] **Step 5: 手动验证一次**

```bash
cd backend
python -m app.cli create-invite --note "首测" --count 1
python -m app.cli list-invites
python -m app.cli usage-report --day 2026-12-21
python -m app.cli list-invites --mine
```

实测输出：

```
JEAVYP4MSBE9
JEAVYP4MSBE9  生成者=管理员  未使用 备注=首测
没有用量记录。
没有任何邀请码。          ← --mine 正确排除了管理员码
```

- [x] **Step 6: 提交**

```bash
git add backend/app/cli.py backend/tests/test_cli.py
git commit -m "feat(管理命令行工具):step 3 - 实现邀请码生成、列表与用量报告"
```

实测另有一条补全提交 `3d2999e`：加上 `--mine` 选项。
