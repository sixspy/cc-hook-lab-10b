from __future__ import annotations
from app.db import 连接
from app.services import 投递, 签名目录, 棚期


def 批量重试待投(限制: int = 20) -> dict:
    # 先按时间窗完成收容/解除；发送器实际读取的仍是“可发待投集合”。
    棚期.同步所有棚期()
    conn = 连接()
    try:
        rows = conn.execute(
            "SELECT 事件号 FROM 事件 WHERE 状态 IN ('待投','投递中') ORDER BY 入队时 LIMIT ?",
            (限制,),
        ).fetchall()
        held_rows = conn.execute(
            "SELECT 事件号 FROM 事件 WHERE 状态='静默持有' ORDER BY 更新时 DESC LIMIT ?",
            (限制,),
        ).fetchall()
    finally:
        conn.close()

    outs = []
    for r in rows:
        try:
            outs.append(投递.投递一次(r["事件号"]))
        except ValueError as e:
            outs.append({"事件号": r["事件号"], "错误": str(e)})

    held_skips = []
    for r in held_rows:
        skip = 棚期._持有结果(r["事件号"])
        skip["批量处理"] = "跳过发送"
        held_skips.append(skip)

    return {
        "条数": len(outs),
        "结果": outs + held_skips,
        "results": outs + held_skips,
        "发送条数": len(outs),
        "sent_count": len(outs),
        "delivered_count": len(outs),
        "静默持有数": len(held_skips),
        "held_count": len(held_skips),
        "quiet_held_count": len(held_skips),
        "持有跳过": held_skips,
        "held_skips": held_skips,
        "签名规": 签名目录.签名规(),
    }
