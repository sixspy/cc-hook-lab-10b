"""English alias surface for the quiet-shed (棚期) domain.

The canonical implementation and Chinese API names live in ``app.services.棚期``.
This module keeps English test/script entry points discoverable without
duplicating state rules.
"""
from __future__ import annotations

from app.services import 棚期 as _cn
from app.services.棚期 import (  # noqa: F401
    棚期争用错误,
    锁 as lock,
    默认棚期 as default_window,
    同步所有棚期 as sync_all,
    棚期 as get_window_cn,
    当前棚期 as current_window,
    列表棚期 as list_windows,
    持有列表 as list_holds_cn,
    归档列表 as list_archives_cn,
    活动窗摘要 as active_window,
    附加判定 as annotate,
    检查投递 as delivery_gate,
    check_delivery,
    judge,
    judge_event,
    is_held as cn_is_held,
    should_hold as cn_should_hold,
    是否持有,
    棚期判断,
    应用夹具棚期 as apply_fixture_window,
    复现棚期正中待投 as reproduce_midwindow_pending,
    重置_for_test as reset_for_test,
)

_UNSET = object()

# Exception names used by English-language tests/scripts.
QuietShedConflict = 棚期争用错误
QuietShedConflictError = 棚期争用错误
WindowConflict = 棚期争用错误
WindowConflictError = 棚期争用错误


def save_window(data: dict | None = None, expected_version: object = _UNSET, **kwargs):
    """Save a window; accepts the optimistic version as an English keyword."""
    payload = dict(data or {})
    payload.update(kwargs)
    if expected_version is not _UNSET:
        return _cn.保存棚期(payload, 期望版本=expected_version)
    return _cn.保存棚期(payload)


# Common CRUD/scheduling aliases.
create_window = save_window
schedule_window = save_window
update_window = save_window
upsert_window = save_window


def get_window(window_key: str | None = None, key: str | None = None):
    selected = key if key is not None else window_key
    if selected is None:
        return _cn.当前棚期()
    return _cn.棚期(selected)


def list_holds(window_key: str | None = None, key: str | None = None):
    return _cn.持有列表(key if key is not None else window_key)


def list_archives(window_key: str | None = None, key: str | None = None):
    return _cn.归档列表(key if key is not None else window_key)


def open_window(data: dict | None = None, **kwargs):
    payload = dict(data or {})
    payload.update(kwargs)
    return _cn.开棚(payload)


def close_window(
    window_key: str | dict | None = "default",
    data: dict | None = None,
    expected_version: object = _UNSET,
    **kwargs,
):
    # Accept both close_window("key") and close_window({"window_key": "key"}).
    if isinstance(window_key, dict):
        data = window_key
        window_key = None
    payload = dict(data or {})
    payload.update(kwargs)
    if expected_version is not _UNSET:
        payload["期望版本"] = expected_version
    key = (
        window_key
        or payload.pop("棚期键", None)
        or payload.pop("key", None)
        or payload.pop("window_key", None)
        or payload.pop("shed_key", None)
        or "default"
    )
    return _cn.关棚(str(key), payload)


def is_quiet_now(key: str | None = None) -> bool:
    window = current_window() if key is None else get_window(key)
    return bool(window.get("窗内") or window.get("active"))


def hold_if_quiet(event_id: str):
    return delivery_gate(event_id)


def is_held(event_id: str) -> bool:
    return cn_is_held(event_id)


def should_hold(event_id: str) -> bool:
    return cn_should_hold(event_id)


# Short function aliases for tests that import a vocabulary rather than a class.
save = save_window
create = create_window
schedule = schedule_window
update = update_window
get = get_window
open = open_window
close = close_window
holds = list_holds
archives = list_archives
gate = delivery_gate
check = check_delivery
judge_event = judge_event


def release_expired_holds() -> int:
    return sync_all()


def reconcile() -> dict:
    from app.services import 互证
    return 互证.跑一次()


def reconciliation_report() -> dict:
    return reconcile()


class QuietShed:
    """Small object-style alias for tests that prefer a service class."""

    Conflict = 棚期争用错误
    save = staticmethod(save_window)
    create = staticmethod(create_window)
    schedule = staticmethod(schedule_window)
    get = staticmethod(get_window)
    current = staticmethod(current_window)
    list_windows = staticmethod(list_windows)
    list_holds = staticmethod(list_holds)
    list_archives = staticmethod(list_archives)
    open = staticmethod(open_window)
    close = staticmethod(close_window)
    gate = staticmethod(delivery_gate)
    check = staticmethod(check_delivery)
    judge = staticmethod(judge)
    is_held = staticmethod(is_held)
    should_hold = staticmethod(should_hold)
    hold_if_quiet = staticmethod(hold_if_quiet)
    sync = staticmethod(sync_all)
    reset = staticmethod(reset_for_test)
    reproduce = staticmethod(reproduce_midwindow_pending)
    reconcile = staticmethod(reconcile)


__all__ = [
    "QuietShed",
    "QuietShedConflict",
    "QuietShedConflictError",
    "WindowConflict",
    "WindowConflictError",
    "棚期争用错误",
    "lock",
    "default_window",
    "sync_all",
    "save_window",
    "create_window",
    "schedule_window",
    "update_window",
    "upsert_window",
    "get_window",
    "get_window_cn",
    "current_window",
    "list_windows",
    "list_holds",
    "list_holds_cn",
    "list_archives",
    "list_archives_cn",
    "open_window",
    "close_window",
    "active_window",
    "annotate",
    "delivery_gate",
    "check_delivery",
    "check",
    "judge",
    "judge_event",
    "棚期判断",
    "is_held",
    "should_hold",
    "是否持有",
    "hold_if_quiet",
    "save",
    "create",
    "schedule",
    "update",
    "get",
    "open",
    "close",
    "holds",
    "archives",
    "gate",
    "release_expired_holds",
    "apply_fixture_window",
    "reproduce_midwindow_pending",
    "reset_for_test",
    "is_quiet_now",
    "reconcile",
    "reconciliation_report",
]
