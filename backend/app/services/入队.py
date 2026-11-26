from __future__ import annotations
import json
import uuid
from app.db import 连接
from app.services import 校验, 棚期
from app.services.时间 import 此刻


def _normalize_body(body: dict) -> dict:
    """兼容中文骨干字段与常见英文/驼峰入队载荷。"""
    source = body or {}
    out = dict(source)

    def pick(keys):
        for k in keys:
            if k in source and source[k] not in (None, ""):
                return source[k]
        return None

    mappings = {
        "事件类型": ("事件类型", "event_type", "eventType", "type", "event", "topic", "event_name"),
        "端点键": ("端点键", "endpoint_key", "endpointKey", "endpoint", "endpoint_id", "endpointId", "端点"),
        "事件号": ("事件号", "event_id", "eventId", "id"),
        "优先级": ("优先级", "priority", "priority_level", "priorityLevel"),
        "载荷摘要": ("载荷摘要", "payload_summary", "payloadSummary", "summary", "摘要"),
    }
    for cn, keys in mappings.items():
        value = pick(keys)
        if value is not None:
            out[cn] = value

    if not out.get("载荷摘要"):
        payload = pick(("payload", "data", "body", "载荷", "内容"))
        if payload is not None:
            if isinstance(payload, str):
                out["载荷摘要"] = payload
            else:
                try:
                    out["载荷摘要"] = json.dumps(payload, ensure_ascii=False, sort_keys=True)
                except (TypeError, ValueError):
                    out["载荷摘要"] = str(payload)
    return out


def 建事件(body: dict) -> dict:
    body = _normalize_body(body)
    类型 = 校验.非空("事件类型", body.get("事件类型"))
    端点键 = 校验.非空("端点键", body.get("端点键"))
    摘要 = str(body.get("载荷摘要") or "")
    优先级 = str(body.get("优先级") or "普通")
    事件号 = str(body.get("事件号") or f"EVT-{uuid.uuid4().hex[:10]}")
    t = 此刻()
    conn = 连接()
    try:
        ep = conn.execute("SELECT * FROM 投递端点 WHERE 端点键=?", (端点键,)).fetchone()
        if not ep:
            raise ValueError("端点不存在")
        if int(ep["启用"]) != 1:
            raise ValueError("端点已停用，拒绝入队")
        if conn.execute("SELECT 1 FROM 事件 WHERE 事件号=?", (事件号,)).fetchone():
            raise ValueError("事件号已存在")
        conn.execute(
            "INSERT INTO 事件(事件号,事件类型,端点键,载荷摘要,优先级,状态,入队时,更新时) VALUES (?,?,?,?,?,?,?,?)",
            (事件号, 类型, 端点键, 摘要, 优先级, "待投", t, t),
        )
        conn.execute("INSERT INTO 操作留痕(时刻,操作,事件号,详情) VALUES (?,?,?,?)",
                     (t, "入队", 事件号, 类型))
        conn.commit()
    finally:
        conn.close()

    # 若当前正处于棚期，立即把新待投收入影子/归档持有轨。
    棚期.同步所有棚期()
    conn = 连接()
    try:
        row = conn.execute("SELECT * FROM 事件 WHERE 事件号=?", (事件号,)).fetchone()
        return dict(row)
    finally:
        conn.close()
