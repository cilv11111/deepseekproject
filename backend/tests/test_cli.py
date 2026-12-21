from datetime import date, datetime, timezone

from sqlalchemy import select

from app.cli import SEARCH_PRICE_PER_1000, PRICE, est_cost, list_invites_rows, usage_summary
from app.models import InviteCode, UsageEvent
from app.services.invites import generate_code
from tests.conftest import create_user


async def test_usage_summary_groups_by_user_and_model(session):
    user = await create_user(session, email="cli-u1@example.com", display_name="小王")
    user_id = user.id
    day = date(2026, 12, 19)

    session.add_all([
        UsageEvent(user_id=user_id, day=day, model="deepseek-flash",
                   prompt_tokens=100, completion_tokens=20, search_count=0),
        UsageEvent(user_id=user_id, day=day, model="deepseek-flash",
                   prompt_tokens=None, completion_tokens=None, search_count=0),
        UsageEvent(user_id=user_id, day=day, model="deepseek-v4-pro",
                   prompt_tokens=50, completion_tokens=10, search_count=3),
    ])
    await session.commit()

    rows = await usage_summary(session, day, day)
    assert len(rows) == 2

    flash = next(r for r in rows if r["model"] == "deepseek-flash")
    pro = next(r for r in rows if r["model"] == "deepseek-v4-pro")

    assert flash["requests"] == 2
    assert flash["prompt_tokens"] == 100
    assert flash["completion_tokens"] == 20
    assert flash["no_usage_count"] == 1
    assert flash["display_name"] == "小王"

    assert pro["requests"] == 1
    assert pro["search_count"] == 3
    assert pro["no_usage_count"] == 0


async def test_usage_summary_date_filter(session):
    user = await create_user(session, email="cli-u2@example.com", display_name="小李")
    user_id = user.id

    session.add_all([
        UsageEvent(user_id=user_id, day=date(2026, 12, 18), model="deepseek-flash",
                   prompt_tokens=10, completion_tokens=1, search_count=0),
        UsageEvent(user_id=user_id, day=date(2026, 12, 19), model="deepseek-flash",
                   prompt_tokens=20, completion_tokens=2, search_count=0),
    ])
    await session.commit()

    only_19 = await usage_summary(session, date(2026, 12, 19), date(2026, 12, 19))
    assert len(only_19) == 1
    assert only_19[0]["prompt_tokens"] == 20

    whole_range = await usage_summary(session, date(2026, 12, 18), date(2026, 12, 19))
    assert len(whole_range) == 1
    assert whole_range[0]["prompt_tokens"] == 30


async def test_usage_summary_empty(session):
    assert await usage_summary(session, date(2026, 1, 1), date(2026, 1, 31)) == []


async def test_usage_summary_groups_across_users(session):
    a = await create_user(session, email="cli-a@example.com", display_name="A")
    b = await create_user(session, email="cli-b@example.com", display_name="B")
    day = date(2026, 12, 19)

    session.add_all([
        UsageEvent(user_id=a.id, day=day, model="deepseek-flash",
                   prompt_tokens=1, completion_tokens=1, search_count=0),
        UsageEvent(user_id=b.id, day=day, model="deepseek-flash",
                   prompt_tokens=2, completion_tokens=2, search_count=0),
    ])
    await session.commit()

    rows = await usage_summary(session, day, day)
    assert len(rows) == 2
    assert {r["user_id"] for r in rows} == {a.id, b.id}


def test_est_cost_for_flash_input_only():
    """1M 输入 tokens，flash → 1.0 元。"""
    cost = est_cost("deepseek-flash", prompt_tokens=1_000_000,
                    completion_tokens=0, search_count=0)
    assert cost == PRICE["deepseek-flash"]["input"]


def test_est_cost_for_pro_output():
    """1M 输出 tokens，pro → 13.5 元。"""
    cost = est_cost("deepseek-v4-pro", prompt_tokens=0,
                    completion_tokens=1_000_000, search_count=0)
    assert cost == PRICE["deepseek-v4-pro"]["output"]


def test_est_cost_includes_search():
    cost = est_cost("deepseek-flash", prompt_tokens=0, completion_tokens=0, search_count=1000)
    assert cost == SEARCH_PRICE_PER_1000


def test_est_cost_handles_none_tokens():
    assert est_cost("deepseek-flash", prompt_tokens=None, completion_tokens=None, search_count=0) == 0.0


def test_est_cost_unknown_model_is_zero():
    assert est_cost("some-other-model", prompt_tokens=1000, completion_tokens=1000, search_count=0) == 0.0


async def test_usage_summary_includes_cost(session):
    user = await create_user(session, email="cli-cost@example.com", display_name="成本")
    day = date(2026, 12, 19)

    session.add(UsageEvent(user_id=user.id, day=day, model="deepseek-flash",
                           prompt_tokens=1_000_000, completion_tokens=0, search_count=0))
    await session.commit()

    rows = await usage_summary(session, day, day)
    assert rows[0]["est_cost_cny"] == 1.0


async def test_generate_admin_codes_have_no_creator(session):
    """管理员 CLI 生成的码 created_by 为 NULL。"""
    invite = await generate_code(session, None, "给小王")
    await session.commit()

    stored = await session.scalar(select(InviteCode).where(InviteCode.code == invite.code))
    assert stored.created_by is None
    assert stored.note == "给小王"


async def test_list_invites_rows_all(session):
    user = await create_user(session, email="cli-owner@example.com", display_name="拥有者")

    admin = await generate_code(session, None)
    mine = await generate_code(session, user.id)
    await session.commit()

    rows = await list_invites_rows(session, mine_only=False)
    assert len(rows) == 2
    creators = {row["creator"] for row in rows}
    assert creators == {"管理员", "拥有者"}


async def test_list_invites_rows_mine_only(session):
    user = await create_user(session, email="cli-owner2@example.com", display_name="拥有者2")

    await generate_code(session, None)
    await generate_code(session, user.id)
    await session.commit()

    rows = await list_invites_rows(session, mine_only=True)
    assert len(rows) == 1
    assert rows[0]["creator"] == "拥有者2"


def test_price_table_covers_both_models():
    assert set(PRICE.keys()) == {"deepseek-flash", "deepseek-v4-pro"}
    for model in PRICE.values():
        assert set(model.keys()) == {"input", "output"}
