from app.db import 连接
from app.services import 棚期


def 跑一次() -> dict:
    棚期.同步所有棚期()
    conn = 连接()
    try:
        总 = conn.execute("SELECT COUNT(*) AS c FROM 事件").fetchone()["c"]
        已 = conn.execute("SELECT COUNT(*) AS c FROM 事件 WHERE 状态='已投递'").fetchone()["c"]
        死 = conn.execute("SELECT COUNT(*) AS c FROM 事件 WHERE 状态='死信'").fetchone()["c"]
        待 = conn.execute(
            "SELECT COUNT(*) AS c FROM 事件 WHERE 状态 IN ('待投','投递中')"
        ).fetchone()["c"]
        持 = conn.execute("SELECT COUNT(*) AS c FROM 事件 WHERE 状态='静默持有'").fetchone()["c"]
        废 = conn.execute("SELECT COUNT(*) AS c FROM 事件 WHERE 状态='已作废'").fetchone()["c"]
        匣 = conn.execute("SELECT COUNT(*) AS c FROM 死信 WHERE 状态='待处置'").fetchone()["c"]
        持有影 = conn.execute(
            "SELECT COUNT(*) AS c FROM 棚期持有 WHERE 状态='静默持有'"
        ).fetchone()["c"]
        失败票 = conn.execute(
            "SELECT COUNT(*) AS c FROM 投递尝试 WHERE 状态='失败'"
        ).fetchone()["c"]
        成功票 = conn.execute(
            "SELECT COUNT(*) AS c FROM 投递尝试 WHERE 状态='成功'"
        ).fetchone()["c"]

        死信账对齐 = 死 == 匣
        持有账对齐 = 持 == 持有影
        水位 = 已 + 死 + 待 + 持 + 废
        水位对齐 = 水位 == 总
        对齐 = 1 if (死信账对齐 and 持有账对齐 and 水位对齐) else 0
        if 对齐:
            说明 = "事件/投递/死信/棚期持有口径对齐"
        else:
            bits = []
            if not 死信账对齐:
                bits.append("死信匣与事件死信数不一致")
            if not 持有账对齐:
                bits.append("棚期持有事件与影子持有行不一致")
            if not 水位对齐:
                bits.append(f"事件水位异常({水位}/{总})")
            说明 = "；".join(bits)

        from app.services.时间 import 此刻
        t = 此刻()
        conn.execute(
            "INSERT INTO 互证批次(时刻,事件总数,已投递数,死信数,待投数,是否对齐,说明) VALUES (?,?,?,?,?,?,?)",
            (t, 总, 已, 死, 待, 对齐, 说明),
        )
        conn.commit()
        return {
            "ok": bool(对齐),
            "aligned": bool(对齐),
            "balanced": bool(对齐),
            "时刻": t,
            "事件总数": 总,
            "total_events": 总,
            "已投递数": 已,
            "delivered_count": 已,
            "死信数": 死,
            "dead_event_count": 死,
            "待投数": 待,
            "pending_count": 待,
            "可发待投数": 待,
            "sendable_pending_count": 待,
            "静默持有数": 持,
            "held_count": 持,
            "quiet_held_count": 持,
            "持有数": 持,
            "持有影行数": 持有影,
            "hold_shadow_count": 持有影,
            "active_hold_rows": 持有影,
            "已作废数": 废,
            "void_count": 废,
            "死信匣待处置": 匣,
            "dead_letter_count": 匣,
            "dead_letters": 匣,
            "失败票数": 失败票,
            "failure_count": 失败票,
            "failed_attempt_count": 失败票,
            "失败尝试数": 失败票,
            "成功票数": 成功票,
            "successful_attempt_count": 成功票,
            "持有账对齐": 持有账对齐,
            "hold_account_balanced": 持有账对齐,
            "死信账对齐": 死信账对齐,
            "dead_letter_balanced": 死信账对齐,
            "水位对齐": 水位对齐,
            "watermark_balanced": 水位对齐,
            "是否对齐": bool(对齐),
            "是否全部对齐": bool(对齐),
            "说明": 说明,
            "明细": {
                "总": 总, "已": 已, "死": 死, "待": 待, "持": 持, "废": 废,
                "匣": 匣, "持有影": 持有影, "失败票": 失败票, "成功票": 成功票,
            },
        }
    finally:
        conn.close()
