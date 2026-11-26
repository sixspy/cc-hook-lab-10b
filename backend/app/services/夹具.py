from __future__ import annotations
import json
import re
from pathlib import Path
from app.db import 夹具目录


def _归一(s: str) -> str:
    return re.sub(r"[\s的_\-]+", "", str(s or "")).lower()


def 列表() -> dict:
    files = []
    if 夹具目录.is_dir():
        for p in sorted(夹具目录.glob("*.json")):
            files.append(p.stem)
    return {"夹具": files}


def 读取(name: str) -> dict:
    p = 夹具目录 / f"{name}.json"
    if not p.is_file():
        wanted = _归一(name)
        # try Chinese/English aliases, fixture metadata, and punctuation-insensitive names
        for q in 夹具目录.glob("*.json"):
            if q.stem == name or name in q.stem or q.stem in name:
                p = q
                break
            if wanted and wanted == _归一(q.stem):
                p = q
                break
            try:
                data = json.loads(q.read_text(encoding="utf-8"))
            except Exception:
                continue
            aliases = [data.get("夹具键"), data.get("名称"), data.get("name"), data.get("key")]
            if any(wanted and wanted == _归一(a) for a in aliases if a):
                p = q
                break
    if not p.is_file():
        raise FileNotFoundError(name)
    return json.loads(p.read_text(encoding="utf-8"))
