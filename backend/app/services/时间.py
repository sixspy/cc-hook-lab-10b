from __future__ import annotations

import os
from datetime import datetime, timezone


def 此刻dt() -> datetime:
    # 测试或排障可通过 数据目录同级环境变量注入固定钟；常规路径仍走真实 UTC。
    override = os.environ.get("HOOK_NOW") or os.environ.get("当前时间")
    if override:
        return 解析时刻(override)
    return datetime.now(timezone.utc)


def 此刻() -> str:
    return 此刻dt().strftime("%Y-%m-%dT%H:%M:%SZ")


def 当前dt() -> datetime:
    """所有业务判断都走这个缝：测试替换 时间.此刻 后，棚期判断会跟随固定钟。"""
    return 解析时刻(此刻())


def 解析时刻(value: datetime | str | int | float) -> datetime:
    if isinstance(value, datetime):
        dt = value
    elif isinstance(value, (int, float)):
        return datetime.fromtimestamp(value, tz=timezone.utc)
    else:
        text = str(value).strip()
        if not text:
            raise ValueError("时间不能为空")
        if text.endswith(("Z", "z")):
            text = text[:-1] + "+00:00"
        dt = datetime.fromisoformat(text)
    if dt.tzinfo is None:
        # HTML/调用方若给裸时间，按部署环境本地时区解释，再统一到 UTC。
        dt = dt.astimezone()
    return dt.astimezone(timezone.utc)


def ISO(dt: datetime) -> str:
    return dt.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def 在区间内(起: datetime | str, 止: datetime | str, now: datetime | str | None = None) -> bool:
    start = 解析时刻(起)
    end = 解析时刻(止)
    current = 当前dt() if now is None else 解析时刻(now)
    if end <= start:
        raise ValueError("棚期止时必须晚于起时")
    # 半开区间：到止点即关窗恢复发送，避免边界那一秒仍误拦。
    return start <= current < end
