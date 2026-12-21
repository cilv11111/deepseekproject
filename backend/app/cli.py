"""管理命令行工具。

用法：
    python -m app.cli create-invite [--note TEXT] [--count N]
    python -m app.cli list-invites
    python -m app.cli usage-report [--day YYYY-MM-DD | --from DATE --to DATE]

不做身份校验：能执行命令即可（单人自托管场景）。
"""

import argparse
import asyncio
import sys
from datetime import date, datetime
from typing import Any

from sqlalchemy import case, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.db import SessionLocal
from app.models import InviteCode, UsageEvent, User
from app.services.invites import generate_code

# 元 / 百万 tokens（按空闲时段价估算；高峰价为倍数，此处取保守低值）
PRICE: dict[str, dict[str, float]] = {
    "deepseek-flash": {"input": 1.0, "output": 4.0},
    "deepseek-v4-pro": {"input": 4.5, "output": 13.5},
}

# 元 / 千次搜索
SEARCH_PRICE_PER_1000 = 5.0


def est_cost(
    model: str,
    prompt_tokens: int | None,
    completion_tokens: int | None,
    search_count: int,
) -> float:
    """估算一次或一组请求的成本（元）。

    token 为 None 的行不计 token 部分；未知模型不计 token 成本。
    """
    cost = 0.0
    prices = PRICE.get(model)
    if prices is not None:
        cost += (prompt_tokens or 0) / 1_000_000 * prices["input"]
        cost += (completion_tokens or 0) / 1_000_000 * prices["output"]
    cost += (search_count or 0) / 1000 * SEARCH_PRICE_PER_1000
    return round(cost, 6)


async def usage_summary(
    session: AsyncSession, day_from: date, day_to: date
) -> list[dict[str, Any]]:
    """按 (用户, 模型) 分组汇总用量与估算成本。"""
    stmt = (
        select(
            UsageEvent.user_id,
            User.display_name,
            UsageEvent.model,
            func.count(UsageEvent.id).label("requests"),
            func.sum(UsageEvent.prompt_tokens).label("prompt_tokens"),
            func.sum(UsageEvent.completion_tokens).label("completion_tokens"),
            func.sum(UsageEvent.search_count).label("search_count"),
            func.sum(
                case((UsageEvent.prompt_tokens.is_(None), 1), else_=0)
            ).label("no_usage_count"),
        )
        .join(User, User.id == UsageEvent.user_id)
        .where(UsageEvent.day >= day_from, UsageEvent.day <= day_to)
        .group_by(UsageEvent.user_id, User.display_name, UsageEvent.model)
        .order_by(UsageEvent.user_id, UsageEvent.model)
    )
    rows = (await session.execute(stmt)).all()

    result: list[dict[str, Any]] = []
    for row in rows:
        prompt_tokens = int(row.prompt_tokens) if row.prompt_tokens is not None else None
        completion_tokens = (
            int(row.completion_tokens) if row.completion_tokens is not None else None
        )
        search_count = int(row.search_count or 0)
        result.append(
            {
                "user_id": row.user_id,
                "display_name": row.display_name,
                "model": row.model,
                "requests": int(row.requests),
                "prompt_tokens": prompt_tokens,
                "completion_tokens": completion_tokens,
                "search_count": search_count,
                "no_usage_count": int(row.no_usage_count or 0),
                "est_cost_cny": est_cost(
                    row.model, prompt_tokens, completion_tokens, search_count
                ),
            }
        )
    return result


def _fmt(value: int | None) -> str:
    return "-" if value is None else str(value)


def print_usage_report(rows: list[dict[str, Any]]) -> None:
    if not rows:
        print("没有用量记录。")
        return

    header = (
        f"{'用户':<10}{'模型':<18}{'请求':>6}{'输入tokens':>12}"
        f"{'输出tokens':>12}{'搜索':>6}{'无数据':>8}{'约成本(元)':>12}"
    )
    print(header)
    print("-" * len(header.encode("utf-8")))
    for row in rows:
        print(
            f"{row['display_name']:<10}{row['model']:<18}{row['requests']:>6}"
            f"{_fmt(row['prompt_tokens']):>12}{_fmt(row['completion_tokens']):>12}"
            f"{row['search_count']:>6}{row['no_usage_count']:>8}"
            f"{row['est_cost_cny']:>12.4f}"
        )
    total = sum(row["est_cost_cny"] for row in rows)
    print("-" * len(header.encode("utf-8")))
    print(f"合计约：{total:.4f} 元")


async def _cmd_create_invite(note: str | None, count: int) -> None:
    async with SessionLocal() as session:
        codes = []
        for _ in range(count):
            invite = await generate_code(session, None, note)
            codes.append(invite.code)
        await session.commit()
    for code in codes:
        print(code)


async def list_invites_rows(
    session: AsyncSession, mine_only: bool = False
) -> list[dict[str, Any]]:
    """列出邀请码。mine_only=True 时只看用户自助生成的（不含管理员码）。"""
    stmt = (
        select(InviteCode, User.display_name)
        .outerjoin(User, User.id == InviteCode.created_by)
        .order_by(InviteCode.created_at.desc())
    )
    if mine_only:
        stmt = stmt.where(InviteCode.created_by.is_not(None))
    rows = (await session.execute(stmt)).all()

    return [
        {
            "code": invite.code,
            "creator": creator_name if creator_name else "管理员",
            "used_by": invite.used_by,
            "note": invite.note,
        }
        for invite, creator_name in rows
    ]


async def _cmd_list_invites(mine: bool = False) -> None:
    async with SessionLocal() as session:
        rows = await list_invites_rows(session, mine_only=mine)

    if not rows:
        print("没有任何邀请码。")
        return

    for row in rows:
        state = f"已被使用 (user {row['used_by']})" if row["used_by"] else "未使用"
        note = f" 备注={row['note']}" if row["note"] else ""
        print(f"{row['code']}  生成者={row['creator']}  {state}{note}")


async def _cmd_usage_report(day_from: date, day_to: date) -> None:
    async with SessionLocal() as session:
        rows = await usage_summary(session, day_from, day_to)
    print_usage_report(rows)


def _parse_date(value: str) -> date:
    return datetime.strptime(value, "%Y-%m-%d").date()


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="app.cli", description="AI 对话应用管理工具")
    sub = parser.add_subparsers(dest="command", required=True)

    create = sub.add_parser("create-invite", help="生成管理员邀请码")
    create.add_argument("--note", default=None, help="备注（给谁用）")
    create.add_argument("--count", type=int, default=1, help="生成数量，默认 1")

    listing = sub.add_parser("list-invites", help="列出所有邀请码")
    listing.add_argument(
        "--mine", action="store_true", help="只列出用户自助生成的码（不含管理员码）"
    )

    report = sub.add_parser("usage-report", help="按用户与模型汇总用量")
    report.add_argument("--day", type=_parse_date, default=None, help="只统计某一天")
    report.add_argument("--from", dest="date_from", type=_parse_date, default=None)
    report.add_argument("--to", dest="date_to", type=_parse_date, default=None)

    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)

    if args.command == "create-invite":
        asyncio.run(_cmd_create_invite(args.note, args.count))
    elif args.command == "list-invites":
        asyncio.run(_cmd_list_invites(args.mine))
    elif args.command == "usage-report":
        today = datetime.now().date()
        if args.day:
            day_from = day_to = args.day
        else:
            day_from = args.date_from or today
            day_to = args.date_to or today
        if day_from > day_to:
            print("错误：起始日期不能晚于结束日期", file=sys.stderr)
            return 2
        asyncio.run(_cmd_usage_report(day_from, day_to))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
