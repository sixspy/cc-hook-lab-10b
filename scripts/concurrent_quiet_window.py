#!/usr/bin/env python3
"""并发改同一扇棚期窗，验证窗界不会串。

用法：
  BASE_URL=http://127.0.0.1:8510 python3 scripts/concurrent_quiet_window.py

脚本只使用标准库；会先登录，再用两整组起止时间并发打同一扇窗。
"""
from __future__ import annotations

import json
import os
import sys
import urllib.error
import urllib.request
from urllib.parse import quote
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from http.cookiejar import CookieJar

BASE = os.environ.get("BASE_URL", "http://127.0.0.1:8500").rstrip("/")
USER = os.environ.get("HOOK_USER", "admin")
PASS = os.environ.get("HOOK_PASS", "123456")
KEY = os.environ.get("SHED_KEY", "race-script-window")


def iso(dt: datetime) -> str:
    return dt.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


jar = CookieJar()
opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(jar))


def call(method: str, path: str, payload: dict | None = None):
    data = None
    headers = {"Accept": "application/json"}
    if payload is not None:
        data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        headers["Content-Type"] = "application/json"
    safe_path = quote(path, safe="/?=&%")
    req = urllib.request.Request(BASE + safe_path, data=data, headers=headers, method=method)
    try:
        with opener.open(req, timeout=10) as r:
            return r.status, json.loads(r.read().decode("utf-8") or "{}")
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read().decode("utf-8") or "{}")


def pair(minus: int, plus: int) -> dict:
    now = datetime.now(timezone.utc).replace(microsecond=0)
    return {
        "棚期键": KEY,
        "起": iso(now - timedelta(minutes=minus)),
        "止": iso(now + timedelta(minutes=plus)),
        "启用": True,
        "工程形态": "影子草稿",
    }


def main() -> int:
    status, body = call("POST", "/api/登录", {"账号": USER, "密码": PASS})
    if status != 200 or not body.get("ok"):
        print(f"登录失败：{status} {body}", file=sys.stderr)
        return 2

    a = pair(11, 21)
    b = pair(31, 41)
    expected = {(a["起"], a["止"]), (b["起"], b["止"])}

    def write_unversioned(i: int):
        return call("POST", "/api/棚期", a if i % 2 == 0 else b)

    with ThreadPoolExecutor(max_workers=16) as pool:
        results = list(pool.map(write_unversioned, range(48)))

    bad_status = [(s, x) for s, x in results if s != 200]
    if bad_status:
        print("存在非 200 写入：", bad_status[:3], file=sys.stderr)
        return 3
    for _, row in results:
        if (row.get("起"), row.get("止")) not in expected:
            print("响应窗界串界：", row, file=sys.stderr)
            return 4

    status, final = call("GET", f"/api/棚期?棚期键={KEY}")
    if status != 200 or (final.get("起"), final.get("止")) not in expected:
        print("最终窗界不是完整 A/B 组：", status, final, file=sys.stderr)
        return 5

    # 乐观锁阶段：所有人拿同一版本改，只能有一个成功，其余必须 409。
    version = int(final["版本"])
    c = pair(13, 23)
    c["期望版本"] = version

    def cas_write(_i: int):
        return call("POST", "/api/棚期", dict(c))

    with ThreadPoolExecutor(max_workers=12) as pool:
        cas = list(pool.map(cas_write, range(12)))
    ok = [x for s, x in cas if s == 200]
    conflict = [x for s, x in cas if s == 409]
    if len(ok) != 1 or len(conflict) != len(cas) - 1:
        print(f"版本争用结果错误：成功 {len(ok)}，409 {len(conflict)}，总 {len(cas)}", file=sys.stderr)
        return 6

    status, last = call("GET", f"/api/棚期?棚期键={KEY}")
    if last.get("起") != c["起"] or last.get("止") != c["止"] or last.get("版本") != version + 1:
        print("CAS 后窗界/版本错误：", last, file=sys.stderr)
        return 7

    print(json.dumps({
        "ok": True,
        "并发整组写入": len(results),
        "最终窗界": [final.get("起"), final.get("止")],
        "CAS成功": len(ok),
        "CAS冲突": len(conflict),
        "结论": "同一扇窗的起止未互相覆盖",
    }, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
