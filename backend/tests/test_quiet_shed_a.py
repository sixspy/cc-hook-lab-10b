import os
import tempfile
from datetime import datetime, timedelta, timezone
from pathlib import Path

_TMP = tempfile.mkdtemp(prefix="quiet-shed-a-")
os.environ.setdefault("数据目录", _TMP)
os.environ["夹具目录"] = str(Path(__file__).resolve().parents[2] / "fixtures")

from app import seed
from app.services import 入队, 投递, 棚期, 签名目录, 夹具


def setup_module():
    seed.初始化库()


def setup_function(_fn):
    棚期.重置_for_test()


def teardown_module(_mod):
    棚期.重置_for_test()


def _iso(dt: datetime) -> str:
    return dt.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _mid_window(**overrides):
    now = datetime.now(timezone.utc).replace(microsecond=0)
    body = {
        "棚期键": "shed-a",
        "起": _iso(now - timedelta(minutes=5)),
        "止": _iso(now + timedelta(minutes=5)),
        "启用": True,
        "工程形态": "影子草稿",
    }
    body.update(overrides)
    return body


def test_棚期正中的待投被收成静默持有且发送口不发不记失败():
    cfg = 棚期.保存棚期(_mid_window())
    assert cfg["窗内"] is True
    assert cfg["状态"] == "静默中"
    assert cfg["工程形态"] == "影子草稿"

    ev = 入队.建事件({
        "事件号": "EVT-QUIET-A-01",
        "事件类型": "invoice.paid",
        "端点键": "ep-partner",
        "载荷摘要": "quiet-a-01",
    })
    assert ev["状态"] == "静默持有"

    detail = 签名目录.事件一条("EVT-QUIET-A-01")
    assert detail["状态"] == "静默持有"
    assert detail["发送判定"] in ("静默持有", "不可发")
    assert detail["棚期"]["窗内"] is True

    result = 投递.投递一次("EVT-QUIET-A-01")
    assert result["状态"] == "静默持有"
    assert result["事件状态"] == "静默持有"
    assert "尝试号" not in result

    detail = 签名目录.事件一条("EVT-QUIET-A-01")
    assert detail["状态"] == "静默持有"
    assert detail["尝试"] == []
    assert detail["死信"] is None


def test_复现夹具键_棚期正中的待投():
    rep = 棚期.复现棚期正中待投()
    eid = rep["事件号"]
    assert rep["棚期"]["窗内"] is True
    assert rep["事件"]["状态"] == "静默持有"

    result = 投递.投递一次(eid)
    assert result["状态"] == "静默持有"
    detail = 签名目录.事件一条(eid)
    assert detail["尝试"] == []
    assert detail["死信"] is None


def test_文件夹具键_棚期正中的待投():
    for 键 in ("quiet_shed_midwindow_pending", "棚期正中的待投", "棚期正中待投"):
        body = 夹具.读取(键)
        assert body["棚期"]
    body = 夹具.读取("quiet_shed_midwindow_pending")
    cfg = 棚期.应用夹具棚期(body["棚期"])
    assert cfg["窗内"] is True
    created = [入队.建事件(item) for item in body["事件"]]
    eid = created[0]["事件号"]
    assert created[0]["状态"] == "静默持有"

    result = 投递.投递一次(eid)
    assert result["状态"] == "静默持有"
    detail = 签名目录.事件一条(eid)
    assert detail["尝试"] == []
    assert detail["死信"] is None


def test_窗外仍然正常发送():
    棚期.保存棚期(_mid_window(
        棚期键="shed-a-out",
        起=_iso(datetime.now(timezone.utc) + timedelta(minutes=20)),
        止=_iso(datetime.now(timezone.utc) + timedelta(minutes=30)),
    ))
    ev = 入队.建事件({
        "事件号": "EVT-QUIET-A-OUTSIDE",
        "事件类型": "invoice.paid",
        "端点键": "ep-partner",
        "载荷摘要": "outside",
    })
    assert ev["状态"] == "待投"
    result = 投递.投递一次("EVT-QUIET-A-OUTSIDE")
    assert result["状态"] == "成功"
