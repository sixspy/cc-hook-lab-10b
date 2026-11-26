import os
import tempfile
from datetime import datetime, timedelta, timezone
from pathlib import Path

_TMP = tempfile.mkdtemp(prefix="quiet-shed-b-")
os.environ.setdefault("数据目录", _TMP)
os.environ["夹具目录"] = str(Path(__file__).resolve().parents[2] / "fixtures")

from app import seed
from app.db import 连接
from app.services import 入队, 投递, 棚期, 互证, 重试, 签名目录, 死信


def setup_module():
    seed.初始化库()


def setup_function(_fn):
    棚期.重置_for_test()


def teardown_module(_mod):
    棚期.重置_for_test()


def _iso(dt: datetime) -> str:
    return dt.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _open_shed(key="shed-b", form="双写归档"):
    now = datetime.now(timezone.utc).replace(microsecond=0)
    return 棚期.保存棚期({
        "棚期键": key,
        "起": _iso(now - timedelta(minutes=5)),
        "止": _iso(now + timedelta(minutes=5)),
        "启用": True,
        "工程形态": form,
    })


def test_静默对账不把持有影子误标成发送失败():
    _open_shed()
    ev = 入队.建事件({
        "事件号": "EVT-QUIET-B-RECONCILE",
        "事件类型": "invoice.paid",
        "端点键": "ep-partner",
        "载荷摘要": "reconcile-shadow",
    })
    eid = ev["事件号"]

    before = 签名目录.事件一条(eid)
    assert before["状态"] == "静默持有"
    assert before["尝试"] == []

    rep = 互证.跑一次()
    assert rep["是否对齐"] is True
    assert rep["是否全部对齐"] is True
    assert rep["静默持有数"] >= 1
    assert "失败票数" in rep

    after = 签名目录.事件一条(eid)
    assert after["状态"] == "静默持有"
    assert after["尝试"] == []
    assert after["死信"] is None

    conn = 连接()
    try:
        失败票 = conn.execute(
            "SELECT COUNT(*) AS c FROM 投递尝试 WHERE 事件号=? AND 状态='失败'",
            (eid,),
        ).fetchone()["c"]
        死信数 = conn.execute(
            "SELECT COUNT(*) AS c FROM 死信 WHERE 事件号=?",
            (eid,),
        ).fetchone()["c"]
        持有影 = conn.execute(
            "SELECT COUNT(*) AS c FROM 棚期持有 WHERE 事件号=? AND 状态='静默持有'",
            (eid,),
        ).fetchone()["c"]
    finally:
        conn.close()

    assert 失败票 == 0
    assert 死信数 == 0
    assert 持有影 == 1


def test_批量发送器只读到可发集合_持有行不进死信():
    _open_shed("shed-b-batch", "影子草稿")
    eid = 入队.建事件({
        "事件号": "EVT-QUIET-B-BATCH",
        "事件类型": "invoice.paid",
        "端点键": "ep-partner",
        "载荷摘要": "batch-held",
    })["事件号"]

    rep = 重试.批量重试待投()
    mine = [x for x in rep["结果"] if x.get("事件号") == eid]
    assert mine and mine[0]["状态"] == "静默持有"

    detail = 签名目录.事件一条(eid)
    assert detail["状态"] == "静默持有"
    assert detail["尝试"] == []
    assert detail["死信"] is None


def test_页面能看见静默持有和窗起止():
    static = Path(__file__).resolve().parents[1] / "app" / "static"
    设置 = (static / "棚期设置.html").read_text(encoding="utf-8")
    队列 = (static / "事件队列.html").read_text(encoding="utf-8")
    详情 = (static / "事件详情.html").read_text(encoding="utf-8")

    assert "棚期" in 设置 and "起" in 设置 and "止" in 设置
    assert "/api/棚期" in 设置
    assert "静默持有" in 队列 or "静默持有" in (static / "common.js").read_text(encoding="utf-8")
    assert "发送判定" in 详情 or "静默持有" in 详情


def test_棚期内死信重投不新增失败票且死信原账保留():
    _open_shed("shed-b-dead", "影子草稿")
    eid = "EVT-demo-05"  # 种子中的待处置死信

    before = 签名目录.事件一条(eid)
    assert before["死信"] is not None
    before_attempts = len(before["尝试"])

    result = 死信.重投(eid)
    assert result["状态"] == "静默持有"
    assert result["held"] is True

    after = 签名目录.事件一条(eid)
    assert after["状态"] == "死信"
    assert after["死信"]["状态"] == "待处置"
    assert len(after["尝试"]) == before_attempts

    conn = 连接()
    try:
        新失败票 = conn.execute(
            "SELECT COUNT(*) AS c FROM 投递尝试 WHERE 事件号=? AND 状态='失败'",
            (eid,),
        ).fetchone()["c"]
        匣数 = conn.execute(
            "SELECT COUNT(*) AS c FROM 死信 WHERE 事件号=? AND 状态='待处置'",
            (eid,),
        ).fetchone()["c"]
    finally:
        conn.close()
    assert 新失败票 == 0
    assert 匣数 == 1
