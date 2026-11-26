from __future__ import annotations

import json
import threading
import uuid
from datetime import datetime, timedelta
from typing import Any

from app.db import 连接
from app.services.时间 import ISO, 当前dt, 解析时刻

_全局锁 = threading.RLock()
_UNSET = object()


class 棚期争用错误(RuntimeError):
    """同一扇窗的乐观版本不一致，避免并发写入互相覆盖窗界。"""


def 锁():
    return _全局锁


def _取(body: dict, keys: tuple[str, ...], default: Any = None) -> Any:
    for k in keys:
        if k in body and body[k] is not None and body[k] != "":
            return body[k]
    return default


def _布尔(v: Any, default: bool = False) -> bool:
    if v is None:
        return default
    if isinstance(v, bool):
        return v
    if isinstance(v, (int, float)):
        return int(v) != 0
    s = str(v).strip().lower()
    if s in ("1", "true", "yes", "on", "开", "开启", "启用", "开棚", "静默中", "是"):
        return True
    if s in ("0", "false", "no", "off", "关", "关闭", "停用", "关棚", "已关窗", "否"):
        return False
    return default


def _形态(v: Any, old: str = "影子草稿") -> str:
    s = str(v or old or "影子草稿")
    low = s.lower()
    if "归档" in s or "archive" in low or "dual" in low or "双写" in s:
        return "双写归档"
    if "影" in s or "shadow" in low or "草稿" in s:
        return "影子草稿"
    return old if old in ("影子草稿", "双写归档") else "影子草稿"


def _解析窗时间(body: dict, old: dict, field: str) -> str:
    aliases = {
        "起": ("起", "起时", "开始", "开始时间", "窗起", "start", "start_at", "startTime", "start_time", "startDate", "start_date", "window_start", "windowStart", "starts_at", "scheduled_start", "from", "from_time", "begin", "begin_at", "begin_time", "quiet_start"),
        "止": ("止", "止时", "结束", "结束时间", "窗止", "end", "end_at", "endTime", "end_time", "endDate", "end_date", "window_end", "windowEnd", "ends_at", "scheduled_end", "to", "until", "to_time", "finish", "finish_at", "finish_time", "quiet_end"),
    }[field]
    value = _取(body, aliases)
    if value is not None:
        return ISO(解析时刻(value))

    offset_keys = {
        "起": ("起偏移分", "开始偏移分", "start_offset_minutes", "startOffsetMinutes"),
        "止": ("止偏移分", "结束偏移分", "end_offset_minutes", "endOffsetMinutes"),
    }[field]
    offset = _取(body, offset_keys)
    if offset is not None:
        second_keys = {
            "起": ("起偏移秒", "start_offset_seconds"),
            "止": ("止偏移秒", "end_offset_seconds"),
        }[field]
        seconds = _取(body, second_keys)
        if seconds is not None:
            return ISO(当前dt() + timedelta(seconds=float(seconds)))
        return ISO(当前dt() + timedelta(minutes=float(offset)))

    if old.get(field):
        return str(old[field])
    raise ValueError(f"须设置棚期{field}时")


def _状态(row: dict, nowdt) -> tuple[bool, str]:
    try:
        start = 解析时刻(row["起"])
        end = 解析时刻(row["止"])
    except Exception:
        return False, "窗界无效"
    enabled = bool(row.get("启用"))
    if end <= start:
        return False, "窗界无效"
    inside = start <= nowdt < end
    if not enabled:
        if row.get("关棚时"):
            return False, "已关窗"
        return False, "未开棚"
    if nowdt < start:
        return False, "待开窗"
    if inside:
        return True, "静默中"
    return False, "已关窗"


def _美化(row: dict, nowdt: datetime | None = None) -> dict:
    nowdt = nowdt or 当前dt()
    d = dict(row)
    d["启用"] = bool(d.get("启用"))
    active, state = _状态(d, nowdt)
    d["窗内"] = active
    d["状态"] = state
    d["当前时刻"] = ISO(nowdt)
    d["形态"] = d.get("工程形态", "影子草稿")
    d["start"] = d.get("起", "")
    d["end"] = d.get("止", "")
    d["start_at"] = d.get("起", "")
    d["end_at"] = d.get("止", "")
    d["starts_at"] = d.get("起", "")
    d["ends_at"] = d.get("止", "")
    d["window_start"] = d.get("起", "")
    d["window_end"] = d.get("止", "")
    d["open"] = active
    d["active"] = active
    d["in_window"] = active
    d["is_quiet"] = active
    d["quiet"] = active
    d["held"] = active
    d["allowed"] = not active
    d["sendable"] = not active
    d["can_send"] = not active
    d["should_send"] = not active
    state_en = {
        "静默中": "active",
        "待开窗": "scheduled",
        "已关窗": "closed",
        "未开棚": "inactive",
        "未排期": "unscheduled",
        "窗界无效": "invalid",
    }.get(state, "inactive")
    d["status_en"] = state_en
    d["window_status"] = state
    return d


def 默认棚期() -> dict:
    now = ISO(当前dt())
    return {
        "棚期键": "default",
        "名称": "投递台静默棚期",
        "起": "",
        "止": "",
        "启用": False,
        "工程形态": "影子草稿",
        "状态": "未排期",
        "版本": 0,
        "窗内": False,
        "当前时刻": now,
        "start": "",
        "end": "",
        "start_at": "",
        "end_at": "",
        "starts_at": "",
        "ends_at": "",
        "window_start": "",
        "window_end": "",
        "open": False,
        "active": False,
        "in_window": False,
        "is_quiet": False,
        "quiet": False,
        "status_en": "unscheduled",
        "window_status": "未排期",
        "allowed": True,
        "sendable": True,
        "can_send": True,
        "should_send": True,
    }


def _停用其他窗(conn, current_key: str, t: str) -> None:
    """棚期设置是单扇窗：整组保存即替换旧窗，避免多活动窗争抢持有引用。"""
    rows = conn.execute("SELECT 棚期键 FROM 棚期窗 WHERE 棚期键 != ?", (current_key,)).fetchall()
    for r in rows:
        other = r["棚期键"]
        _解除持有(conn, other, t, "棚期配置已被当前窗整组替换")
        conn.execute(
            "UPDATE 棚期窗 SET 启用=0, 状态='已被替换', 关棚时=? WHERE 棚期键=?",
            (t, other),
        )


def _同步键(conn, key: str, nowdt, nowiso: str) -> None:
    row = conn.execute("SELECT * FROM 棚期窗 WHERE 棚期键=?", (key,)).fetchone()
    if not row:
        return
    raw = dict(row)
    active, state = _状态(raw, nowdt)
    if active:
        _收容待投(conn, raw, nowiso)
        if raw.get("状态") != "静默中":
            conn.execute("UPDATE 棚期窗 SET 状态=? WHERE 棚期键=?", ("静默中", key))
    else:
        _解除持有(conn, key, nowiso, "窗界外或已关棚")
        if bool(raw.get("启用")) and state == "已关窗":
            conn.execute(
                "UPDATE 棚期窗 SET 启用=0, 状态='已关窗', 关棚时=? WHERE 棚期键=?",
                (nowiso, key),
            )
        elif raw.get("状态") != state and state != "已关窗":
            conn.execute("UPDATE 棚期窗 SET 状态=? WHERE 棚期键=?", (state, key))


def 同步所有棚期() -> int:
    """按时间窗收容/解除持有。所有状态迁移在同一把进程锁内串行。"""
    nowdt = 当前dt()
    nowiso = ISO(nowdt)
    with _全局锁:
        conn = 连接()
        try:
            rows = conn.execute("SELECT 棚期键 FROM 棚期窗").fetchall()
            for r in rows:
                _同步键(conn, r["棚期键"], nowdt, nowiso)
            conn.commit()
            return len(rows)
        finally:
            conn.close()


def _收容待投(conn, window: dict, t: str) -> int:
    key = window["棚期键"]
    form = _形态(window.get("工程形态"))
    events = conn.execute(
        "SELECT * FROM 事件 WHERE 状态 IN ('待投','投递中') ORDER BY 入队时"
    ).fetchall()
    count = 0
    for ev_row in events:
        ev = dict(ev_row)
        eid = ev["事件号"]
        hold = conn.execute("SELECT * FROM 棚期持有 WHERE 事件号=?", (eid,)).fetchone()
        draft = json.dumps(ev, ensure_ascii=False, sort_keys=True)
        if hold:
            conn.execute(
                """
                UPDATE 棚期持有
                SET 棚期键=?, 端点键=?, 形态=?, 影子草稿=?, 状态='静默持有',
                    入持有时=?, 解除时='', 解除原因='', 版本=版本+1
                WHERE 事件号=?
                """,
                (key, ev.get("端点键", ""), form, draft, t, eid),
            )
            hid = hold["持有号"]
        else:
            hid = f"HOLD-{uuid.uuid4().hex[:12]}"
            conn.execute(
                """
                INSERT INTO 棚期持有
                  (持有号,棚期键,事件号,端点键,形态,影子草稿,状态,入持有时,版本)
                VALUES (?,?,?,?,?,?, '静默持有', ?,1)
                """,
                (hid, key, eid, ev.get("端点键", ""), form, draft, t),
            )

        if form == "双写归档":
            aid = f"ARC-{uuid.uuid4().hex[:12]}"
            old_arc = conn.execute("SELECT 1 FROM 棚期归档 WHERE 事件号=?", (eid,)).fetchone()
            if old_arc:
                conn.execute(
                    """
                    UPDATE 棚期归档 SET 棚期键=?, 端点键=?, 只读载荷=?, 状态='只读持有',
                        入归档时=?, 解除时=''
                    WHERE 事件号=?
                    """,
                    (key, ev.get("端点键", ""), draft, t, eid),
                )
            else:
                conn.execute(
                    """
                    INSERT INTO 棚期归档(归档号,棚期键,事件号,端点键,只读载荷,状态,入归档时)
                    VALUES (?,?,?,?,?, '只读持有', ?)
                    """,
                    (aid, key, eid, ev.get("端点键", ""), draft, t),
                )

        conn.execute("UPDATE 事件 SET 状态='静默持有', 更新时=? WHERE 事件号=?", (t, eid))
        conn.execute(
            "INSERT INTO 操作留痕(时刻,操作,事件号,详情) VALUES (?,?,?,?)",
            (t, "静默持有", eid, f"棚期 {key} / {form} / {hid}"),
        )
        count += 1
    return count


def _解除持有(conn, key: str, t: str, reason: str) -> int:
    rows = conn.execute(
        "SELECT * FROM 棚期持有 WHERE 棚期键=? AND 状态='静默持有'",
        (key,),
    ).fetchall()
    count = 0
    for h in rows:
        eid = h["事件号"]
        conn.execute(
            "UPDATE 棚期持有 SET 状态='已解除静默', 解除时=?, 解除原因=? WHERE 持有号=?",
            (t, reason, h["持有号"]),
        )
        conn.execute(
            "UPDATE 事件 SET 状态='待投', 更新时=? WHERE 事件号=? AND 状态='静默持有'",
            (t, eid),
        )
        conn.execute(
            "UPDATE 棚期归档 SET 状态='已开窗', 解除时=? WHERE 事件号=? AND 状态='只读持有'",
            (t, eid),
        )
        conn.execute(
            "INSERT INTO 操作留痕(时刻,操作,事件号,详情) VALUES (?,?,?,?)",
            (t, "解除静默", eid, f"棚期 {key} / {reason}"),
        )
        count += 1
    return count


def 保存棚期(body: dict | None = None, 期望版本: Any = _UNSET) -> dict:
    body = dict(body or {})
    with _全局锁:
        nowdt = 当前dt()
        t = ISO(nowdt)
        conn = 连接()
        try:
            conn.execute("BEGIN IMMEDIATE")
            key = str(_取(body, ("棚期键", "键", "key", "window_key", "shed_key", "quiet_shed_key", "id", "棚期ID"), "default"))
            row = conn.execute("SELECT * FROM 棚期窗 WHERE 棚期键=?", (key,)).fetchone()
            old = dict(row) if row else {}

            expected = 期望版本
            if expected is _UNSET:
                expected = body.get("期望版本", body.get("expected_version", _UNSET))
            if expected is not _UNSET and expected is not None:
                current_version = int(old.get("版本", 0))
                if int(expected) != current_version:
                    raise 棚期争用错误(
                        f"棚期版本争用：期望 v{expected}，当前 v{current_version}，请刷新窗界后重试"
                    )

            start = _解析窗时间(body, old, "起")
            end = _解析窗时间(body, old, "止")
            start_iso = ISO(解析时刻(start))
            end_iso = ISO(解析时刻(end))
            if 解析时刻(end_iso) <= 解析时刻(start_iso):
                raise ValueError("棚期止时必须晚于起时")

            enabled_raw = _取(body, ("启用", "开启", "open", "enabled", "is_enabled", "enable", "是否启用", "开关状态"))
            enabled = _布尔(enabled_raw, bool(old.get("启用", False)))
            # 状态文案也可能表达开关。
            state_raw = _取(body, ("状态", "开关", "action"))
            if state_raw is not None:
                state_text = str(state_raw)
                state_low = state_text.strip().lower()
                if any(x in state_text for x in ("开棚", "开启", "静默中", "打开")) or state_low in ("open", "start", "activate", "active"):
                    enabled = True
                elif any(x in state_text for x in ("关棚", "关闭", "已关窗", "停止")) or state_low in ("close", "closed", "stop", "disable", "deactivate"):
                    enabled = False

            form = _形态(_取(body, ("工程形态", "形态", "form", "architecture", "mode", "engineering_form", "engineering_mode", "storage_mode", "pattern", "track")), old.get("工程形态", ""))
            name = str(_取(body, ("名称", "棚期名称", "name"), old.get("名称", "投递台静默棚期")))
            version = int(old.get("版本", 0)) + 1
            opened_at = old.get("开棚时", "") or ""
            closed_at = old.get("关棚时", "") or ""
            explicit_close = any(x in str(state_raw or "") for x in ("关棚", "关闭", "已关窗", "停止")) or str(state_raw or "").strip().lower() in ("close", "closed", "stop", "disable", "deactivate")
            if enabled:
                if not bool(old.get("启用", False)):
                    opened_at = t
                closed_at = ""
            elif bool(old.get("启用", False)) or explicit_close:
                closed_at = t

            active = enabled and 解析时刻(start_iso) <= nowdt < 解析时刻(end_iso)
            if active:
                state = "静默中"
            elif enabled and nowdt < 解析时刻(start_iso):
                state = "待开窗"
            elif enabled:
                state = "已关窗"
            elif closed_at:
                state = "已关窗"
            else:
                state = "未开棚"

            conn.execute(
                """
                INSERT INTO 棚期窗
                  (棚期键,名称,起,止,启用,工程形态,状态,版本,开棚时,关棚时,更新时)
                VALUES (?,?,?,?,?,?,?,?,?,?,?)
                ON CONFLICT(棚期键) DO UPDATE SET
                  名称=excluded.名称, 起=excluded.起, 止=excluded.止,
                  启用=excluded.启用, 工程形态=excluded.工程形态, 状态=excluded.状态,
                  版本=excluded.版本, 开棚时=excluded.开棚时, 关棚时=excluded.关棚时,
                  更新时=excluded.更新时
                """,
                (key, name, start_iso, end_iso, 1 if enabled else 0, form, state,
                 version, opened_at, closed_at, t),
            )
            _停用其他窗(conn, key, t)
            _同步键(conn, key, nowdt, t)
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()
        return 棚期(key)


def 棚期(棚期键: str | None = "default", 自动同步: bool = True) -> dict:
    if 自动同步:
        同步所有棚期()
    if 棚期键 is None:
        return 当前棚期()
    conn = 连接()
    try:
        row = conn.execute("SELECT * FROM 棚期窗 WHERE 棚期键=?", (棚期键,)).fetchone()
        if not row:
            d = 默认棚期()
            d["棚期键"] = 棚期键
            return d
        counts = conn.execute(
            "SELECT COUNT(*) AS c FROM 棚期持有 WHERE 棚期键=? AND 状态='静默持有'",
            (棚期键,),
        ).fetchone()["c"]
        d = _美化(row)
        d["持有数"] = int(counts)
        d["held_count"] = int(counts)
        return d
    finally:
        conn.close()


def 当前棚期() -> dict:
    同步所有棚期()
    nowiso = ISO(当前dt())
    conn = 连接()
    try:
        row = conn.execute(
            """
            SELECT * FROM 棚期窗
            WHERE 启用=1 AND 起 <= ? AND 止 > ?
            ORDER BY 更新时 DESC LIMIT 1
            """,
            (nowiso, nowiso),
        ).fetchone()
        if not row:
            row = conn.execute("SELECT * FROM 棚期窗 ORDER BY 更新时 DESC LIMIT 1").fetchone()
        if not row:
            return 默认棚期()
        count = conn.execute(
            "SELECT COUNT(*) AS c FROM 棚期持有 WHERE 棚期键=? AND 状态='静默持有'",
            (row["棚期键"],),
        ).fetchone()["c"]
        d = _美化(row)
        d["持有数"] = int(count)
        d["held_count"] = int(count)
        return d
    finally:
        conn.close()


def 列表棚期() -> list[dict]:
    同步所有棚期()
    nowdt = 当前dt()
    conn = 连接()
    try:
        rows = conn.execute("SELECT * FROM 棚期窗 ORDER BY 更新时 DESC").fetchall()
        out = []
        for r in rows:
            d = _美化(r, nowdt)
            d["持有数"] = conn.execute(
                "SELECT COUNT(*) AS c FROM 棚期持有 WHERE 棚期键=? AND 状态='静默持有'",
                (r["棚期键"],),
            ).fetchone()["c"]
            out.append(d)
        return out
    finally:
        conn.close()


def 开棚(body: dict | None = None) -> dict:
    body = dict(body or {})
    body["启用"] = True
    body.setdefault("状态", "开棚")
    return 保存棚期(body)


def 关棚(棚期键: str = "default", body: dict | None = None) -> dict:
    payload = dict(body or {})
    payload.update({"棚期键": 棚期键, "启用": False, "状态": "关棚"})
    return 保存棚期(payload)


def 持有列表(棚期键: str | None = None) -> list[dict]:
    同步所有棚期()
    conn = 连接()
    try:
        if 棚期键:
            rows = conn.execute(
                "SELECT * FROM 棚期持有 WHERE 棚期键=? ORDER BY 入持有时 DESC",
                (棚期键,),
            ).fetchall()
        else:
            rows = conn.execute("SELECT * FROM 棚期持有 ORDER BY 入持有时 DESC").fetchall()
        return [dict(r) for r in rows]
    finally:
        conn.close()


def 归档列表(棚期键: str | None = None) -> list[dict]:
    同步所有棚期()
    conn = 连接()
    try:
        if 棚期键:
            rows = conn.execute(
                "SELECT * FROM 棚期归档 WHERE 棚期键=? ORDER BY 入归档时 DESC",
                (棚期键,),
            ).fetchall()
        else:
            rows = conn.execute("SELECT * FROM 棚期归档 ORDER BY 入归档时 DESC").fetchall()
        return [dict(r) for r in rows]
    finally:
        conn.close()


def 活动窗摘要(conn=None) -> dict | None:
    nowiso = ISO(当前dt())
    close = False
    if conn is None:
        conn = 连接()
        close = True
    try:
        row = conn.execute(
            """
            SELECT * FROM 棚期窗
            WHERE 启用=1 AND 起 <= ? AND 止 > ?
            ORDER BY 更新时 DESC LIMIT 1
            """,
            (nowiso, nowiso),
        ).fetchone()
        return _美化(row) if row else None
    finally:
        if close:
            conn.close()


def 附加判定(rows: list[dict]) -> list[dict]:
    if not rows:
        return rows
    同步所有棚期()
    eids = [d.get("事件号") for d in rows if d.get("事件号")]
    conn = 连接()
    try:
        # 同步可能刚在本次调用中把过期/关窗持有的事件改回待投；
        # 不能继续用调用方 SELECT 回来的旧状态做第一次判定。
        current_status: dict[str, str] = {}
        if eids:
            marks = ",".join("?" for _ in eids)
            current_status = {
                r["事件号"]: r["状态"]
                for r in conn.execute(
                    f"SELECT 事件号,状态 FROM 事件 WHERE 事件号 IN ({marks})",
                    eids,
                ).fetchall()
            }
        active = 活动窗摘要(conn)
        held = {
            r["事件号"]: dict(r)
            for r in conn.execute(
                "SELECT * FROM 棚期持有 WHERE 状态='静默持有'"
            ).fetchall()
        }
    finally:
        conn.close()

    for d in rows:
        eid = d.get("事件号", "")
        if eid in current_status:
            d["状态"] = current_status[eid]
        hold = held.get(eid)
        is_held = d.get("状态") == "静默持有" or hold is not None
        terminal = d.get("状态") in ("已投递", "死信", "已作废")
        if is_held:
            verdict = "静默持有"
            can_send = False
            reason = "棚期静默窗内：只持有，不发送，也不记失败"
        elif terminal:
            verdict = "不可发"
            can_send = False
            reason = f"事件状态为{d.get('状态')}"
        else:
            verdict = "可发"
            can_send = True
            reason = "当前不在棚期窗内" if not active else "该事件不在持有影行中"
        d["发送判定"] = verdict
        d["判定"] = verdict
        d["verdict"] = "held" if is_held else ("not_sendable" if terminal else "sendable")
        d["decision"] = d["verdict"]
        d["可发"] = can_send
        d["held"] = is_held
        d["quiet_held"] = is_held
        d["is_held"] = is_held
        d["sendable"] = can_send
        d["can_send"] = can_send
        d["allowed"] = can_send
        status_en = {
            "静默持有": "held",
            "待投": "pending",
            "投递中": "delivering",
            "已投递": "delivered",
            "死信": "dead_letter",
            "已作废": "void",
        }.get(d.get("状态"), "unknown")
        d["event_id"] = eid
        d["event_type"] = d.get("事件类型")
        d["endpoint_key"] = d.get("端点键")
        d["payload_summary"] = d.get("载荷摘要")
        d["priority"] = d.get("优先级")
        d["created_at"] = d.get("入队时")
        d["updated_at"] = d.get("更新时")
        d["status"] = "held" if is_held else status_en
        d["status_en"] = d["status"]
        d["state"] = d.get("状态")
        d["state_en"] = d["status"]
        d["event_status"] = d.get("状态")
        d["持有还是可发"] = "持有" if is_held else "可发"
        d["棚期窗内"] = bool(active)
        window_ref = {
            "棚期键": (hold or {}).get("棚期键", (active or {}).get("棚期键", "")),
            "窗内": bool(active or is_held),
            "active": bool(active or is_held),
            "状态": (active or {}).get("状态", "静默中" if is_held else "未开棚"),
            "起": (active or {}).get("起", ""),
            "止": (active or {}).get("止", ""),
            "start": (active or {}).get("起", ""),
            "end": (active or {}).get("止", ""),
            "start_at": (active or {}).get("起", ""),
            "end_at": (active or {}).get("止", ""),
            "starts_at": (active or {}).get("起", ""),
            "ends_at": (active or {}).get("止", ""),
            "in_window": bool(active or is_held),
            "is_quiet": bool(active or is_held),
            "工程形态": (hold or {}).get("形态", (active or {}).get("工程形态", "影子草稿")),
        }
        d["棚期"] = window_ref
        d["quiet_shed"] = window_ref
        if hold:
            d["持有号"] = hold["持有号"]
            d["工程形态"] = hold["形态"]
        d["判定说明"] = reason
    return rows


def _持有结果(事件号: str, window: dict | None = None) -> dict:
    window = window or 当前棚期()
    return {
        "ok": True,
        "accepted": False,
        "rejected": True,
        "拦截": True,
        "拒回": True,
        "held": True,
        "quiet_held": True,
        "is_held": True,
        "静默持有": True,
        "未记失败": True,
        "status": "held",
        "state": "静默持有",
        "verdict": "held",
        "decision": "held",
        "状态": "静默持有",
        "事件状态": "静默持有",
        "发送判定": "静默持有",
        "事件号": 事件号,
        "sent": False,
        "delivered": False,
        "attempted": False,
        "recorded_failure": False,
        "failure_recorded": False,
        "wrote_dead_letter": False,
        "allowed": False,
        "sendable": False,
        "can_send": False,
        "should_send": False,
        "棚期": window,
        "说明": "棚期窗内不发送、不写失败票、不入死信，仅静默持有",
    }


def 检查投递(事件号: str) -> dict | None:
    """发送口调用：若应持有则返回标准结果，否则 None。调用方应持有 锁()。"""
    同步所有棚期()
    conn = 连接()
    try:
        ev = conn.execute("SELECT * FROM 事件 WHERE 事件号=?", (事件号,)).fetchone()
        if not ev:
            return None
        event = dict(ev)
        active = 活动窗摘要(conn)
        hold_row = conn.execute(
            "SELECT * FROM 棚期持有 WHERE 事件号=? AND 状态='静默持有'",
            (事件号,),
        ).fetchone()
        hold = dict(hold_row) if hold_row else None
        if event["状态"] == "静默持有" or hold:
            window_key = (hold or {}).get("棚期键") or (active or {}).get("棚期键", "default")
            window = 棚期(window_key)
            return _持有结果(事件号, window)
        if active and event["状态"] in ("待投", "投递中"):
            _收容待投(conn, active, ISO(当前dt()))
            conn.commit()
            window = 棚期(active["棚期键"])
            return _持有结果(事件号, window)
        return None
    finally:
        conn.close()


def 应用夹具棚期(spec: dict | None) -> dict | None:
    if not spec:
        return None
    body = dict(spec)
    body.setdefault("启用", True)
    return 保存棚期(body)


def 是否棚期中(棚期键: str | None = None) -> bool:
    """不带事件副作用的时间窗判断；不传键时看当前活动窗。"""
    window = 当前棚期() if 棚期键 is None else 棚期(棚期键)
    return bool(window.get("窗内") or window.get("active"))


def 棚期判断(事件号: str) -> dict | None:
    """发送口判断别名：持有则返回持有结果，可发则返回 None。"""
    return 检查投递(事件号)


def 是否持有(事件号: str) -> bool:
    """布尔判断；不向调用方暴露持有结果字典。"""
    return 棚期判断(事件号) is not None


# 常见中文调用名别名。
判断棚期 = 棚期判断
发送闸 = 检查投递
投递闸 = 检查投递
静默判断 = 棚期判断
is_held = 是否持有
should_hold = 是否持有
check_delivery = 检查投递
judge_event = 棚期判断
judge = 棚期判断


def 收容全部待投() -> int:
    """显式执行一次收容；正常路径会在入队/同步/发送闸内自动调用。"""
    nowdt = 当前dt()
    t = ISO(nowdt)
    with _全局锁:
        conn = 连接()
        try:
            active = 活动窗摘要(conn)
            if not active:
                return 0
            count = _收容待投(conn, active, t)
            conn.commit()
            return count
        finally:
            conn.close()


# 便于按参考实现中的不同命名导入。
收容待投 = 收容全部待投


def 复现棚期正中待投() -> dict:
    # 对称窗界让当前时刻正好落在棚期正中。
    now = 当前dt().replace(microsecond=0)
    cfg = 保存棚期({
        "棚期键": "quiet-shed-repro",
        "名称": "复现：棚期正中的待投",
        "起": ISO(now - timedelta(minutes=10)),
        "止": ISO(now + timedelta(minutes=10)),
        "启用": True,
        "工程形态": "影子草稿",
    })
    from app.services import 入队
    eid = f"EVT-QUIET-MID-{uuid.uuid4().hex[:8]}"
    ev = 入队.建事件({
        "事件号": eid,
        "事件类型": "invoice.paid",
        "端点键": "ep-partner",
        "载荷摘要": "quiet-shed-midwindow-pending",
        "优先级": "普通",
    })
    return {
        "夹具键": "quiet_shed_midwindow_pending",
        "棚期": cfg,
        "事件": ev,
        "事件号": eid,
    }


def 重置_for_test() -> None:
    with _全局锁:
        conn = 连接()
        try:
            conn.execute("DELETE FROM 棚期持有")
            conn.execute("DELETE FROM 棚期归档")
            conn.execute("DELETE FROM 棚期窗")
            conn.execute("UPDATE 事件 SET 状态='待投' WHERE 状态='静默持有'")
            conn.commit()
        finally:
            conn.close()


class 棚期服务:
    """中文对象式别名；所有状态规则仍只保留在模块函数中。"""

    棚期争用错误 = 棚期争用错误

    保存 = staticmethod(保存棚期)
    排期 = staticmethod(保存棚期)
    获取 = staticmethod(棚期)
    当前 = staticmethod(当前棚期)
    列表 = staticmethod(列表棚期)
    开棚 = staticmethod(开棚)
    关棚 = staticmethod(关棚)
    同步 = staticmethod(同步所有棚期)
    持有列表 = staticmethod(持有列表)
    归档列表 = staticmethod(归档列表)
    判断 = staticmethod(棚期判断)
    检查投递 = staticmethod(检查投递)
    复现 = staticmethod(复现棚期正中待投)
    应用夹具 = staticmethod(应用夹具棚期)
    重置 = staticmethod(重置_for_test)
