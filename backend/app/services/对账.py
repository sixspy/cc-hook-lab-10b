"""对账别名服务。

仓库主链原称“互证”；棚期需求中称“静默对账”。这里保留薄别名，
避免两套统计实现漂移。
"""
from __future__ import annotations

from app.services import 互证
from app.services.互证 import 跑一次


def 对账一次() -> dict:
    return 跑一次()


def 棚期对账() -> dict:
    return 跑一次()


__all__ = ["跑一次", "对账一次", "棚期对账", "互证"]
