import os
import tempfile
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from pathlib import Path

_TMP = tempfile.mkdtemp(prefix="quiet-shed-c-")
os.environ.setdefault("数据目录", _TMP)
os.environ["夹具目录"] = str(Path(__file__).resolve().parents[2] / "fixtures")

from app import seed
from app.services import 入队, 投递, 棚期, 签名目录


def setup_module():
    seed.初始化库()


def setup_function(_fn):
    棚期.重置_for_test()


def teardown_module(_mod):
    棚期.重置_for_test()


def _iso(dt: datetime) -> str:
    return dt.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _pair(minutes_a, minutes_b, enabled):
    now = datetime.now(timezone.utc).replace(microsecond=0)
    return {
        "棚期键": "shed-c-race",
        "起": _iso(now - timedelta(minutes=minutes_a)),
        "止": _iso(now + timedelta(minutes=minutes_b)),
        "启用": enabled,
        "工程形态": "影子草稿",
    }


def test_并发改同一扇窗不会串改起止边界():
    first = _pair(10, 20, True)
    second = _pair(30, 40, True)
    expected = {(first["起"], first["止"]), (second["起"], second["止"])}

    def save(i):
        return 棚期.保存棚期(first if i % 2 == 0 else second)

    with ThreadPoolExecutor(max_workers=16) as pool:
        results = list(pool.map(save, range(40)))

    for row in results:
        assert (row["起"], row["止"]) in expected
        assert row["棚期键"] == "shed-c-race"

    final = 棚期.棚期("shed-c-race")
    assert (final["起"], final["止"]) in expected
    # 关键：不能出现 A 起 + B 止 这类互相覆盖后的拼接窗界。
    assert (final["起"], final["止"]) == (first["起"], first["止"]) or \
           (final["起"], final["止"]) == (second["起"], second["止"])


def test_带版本的旧写入不能覆盖新窗界():
    cfg = 棚期.保存棚期(_pair(5, 6, True))
    stale_version = cfg["版本"]
    newer = 棚期.保存棚期(_pair(7, 8, True), 期望版本=stale_version)
    assert newer["版本"] == stale_version + 1

    try:
        棚期.保存棚期(_pair(9, 10, True), 期望版本=stale_version)
    except 棚期.棚期争用错误:
        pass
    else:
        raise AssertionError("旧版本写入必须报棚期争用，不能覆盖新窗界")

    final = 棚期.棚期("shed-c-race")
    assert final["起"] == newer["起"]
    assert final["止"] == newer["止"]


def test_关窗后持有行解除且恢复发送():
    now = datetime.now(timezone.utc).replace(microsecond=0)
    棚期.保存棚期({
        "棚期键": "shed-c-close",
        "起": _iso(now - timedelta(minutes=5)),
        "止": _iso(now + timedelta(minutes=5)),
        "启用": True,
        "工程形态": "影子草稿",
    })
    eid = 入队.建事件({
        "事件号": "EVT-QUIET-C-CLOSE",
        "事件类型": "invoice.paid",
        "端点键": "ep-partner",
        "载荷摘要": "close-release",
    })["事件号"]
    assert 签名目录.事件一条(eid)["状态"] == "静默持有"

    closed = 棚期.关棚("shed-c-close")
    assert closed["窗内"] is False
    assert closed["状态"] in ("已关窗", "已解除")
    assert 签名目录.事件一条(eid)["状态"] == "待投"

    result = 投递.投递一次(eid)
    assert result["状态"] == "成功"


def test_时间越界后首次读取就解除持有而不依赖第二次刷新(monkeypatch):
    from app.services import 时间

    end = datetime(2030, 1, 2, 12, 0, 0, tzinfo=timezone.utc).replace(microsecond=0)
    inside = end - timedelta(minutes=5)

    def _clock(dt):
        return lambda: dt.strftime("%Y-%m-%dT%H:%M:%SZ")

    monkeypatch.setattr(时间, "此刻", _clock(inside))
    棚期.保存棚期({
        "棚期键": "shed-c-expiry-read",
        "起": _iso(end - timedelta(minutes=10)),
        "止": _iso(end),
        "启用": True,
        "工程形态": "影子草稿",
    })
    eid = 入队.建事件({
        "事件号": "EVT-QUIET-C-EXPIRY-READ",
        "事件类型": "invoice.paid",
        "端点键": "ep-partner",
        "载荷摘要": "expiry-first-read",
    })["事件号"]
    assert 签名目录.事件一条(eid)["状态"] == "静默持有"

    monkeypatch.setattr(时间, "此刻", _clock(end))
    first_read = 签名目录.事件一条(eid)
    assert first_read["状态"] == "待投"
    assert first_read["held"] is False
    assert first_read["可发"] is True
    assert first_read["判定"] == "可发"


def test_窗止边界采用半开区间_到点即可发(monkeypatch):
    from app.services import 时间

    fixed = datetime(2030, 1, 1, 12, 0, 0, tzinfo=timezone.utc).replace(microsecond=0)
    monkeypatch.setattr(时间, "此刻", lambda: fixed.strftime("%Y-%m-%dT%H:%M:%SZ"))

    棚期.保存棚期({
        "棚期键": "shed-c-boundary",
        "起": _iso(fixed - timedelta(minutes=10)),
        "止": _iso(fixed),  # 半开区间：止点不持有
        "启用": True,
        "工程形态": "影子草稿",
    })
    eid = 入队.建事件({
        "事件号": "EVT-QUIET-C-BOUNDARY",
        "事件类型": "invoice.paid",
        "端点键": "ep-partner",
        "载荷摘要": "boundary-release",
    })["事件号"]

    detail = 签名目录.事件一条(eid)
    assert detail["状态"] == "待投"
    assert detail["可发"] is True
    result = 投递.投递一次(eid)
    assert result["状态"] == "成功"
