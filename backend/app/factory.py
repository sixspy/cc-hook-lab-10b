from __future__ import annotations
import os
from pathlib import Path
from flask import Flask, jsonify, redirect, request, send_from_directory

from app import seed
from app.services import 会话, 入队, 投递, 死信, 重试, 互证, 端点, 夹具, 说明, 签名目录, 棚期

_STATIC = Path(__file__).resolve().parent / "static"


def create_app() -> Flask:
    app = Flask(__name__, static_folder=str(_STATIC), static_url_path="")
    app.secret_key = os.environ.get("密钥", "hook-lab-dev")

    @app.before_request
    def _gate():
        public_api = ("/api/登录", "/api/login", "/api/auth/login")
        if request.path.startswith("/api/") and request.path not in public_api:
            if not 会话.已登录():
                return jsonify({"错误": "未登录", "error": "unauthorized", "message": "未登录"}), 401
        return None

    @app.route("/login")
    def 登录页():
        return send_from_directory(_STATIC, "login.html")

    @app.get("/棚期设置")
    def 棚期设置页无后缀():
        return send_from_directory(_STATIC, "棚期设置.html")

    @app.get("/quiet-shed")
    def quiet_shed页无后缀():
        return send_from_directory(_STATIC, "quiet-shed.html")

    @app.get("/quiet_shed")
    def quiet_shed下划线页无后缀():
        return send_from_directory(_STATIC, "quiet_shed.html")

    @app.get("/shed")
    def shed页无后缀():
        return send_from_directory(_STATIC, "shed.html")

    @app.get("/quiet-shed/settings")
    def quiet_shed_settings页无后缀():
        return send_from_directory(_STATIC, "quiet-shed-settings.html")

    @app.get("/settings")
    def settings页无后缀():
        return send_from_directory(_STATIC, "settings.html")

    @app.route("/")
    def 首页():
        return send_from_directory(_STATIC, "index.html")

    @app.route("/<path:name>")
    def 静态页(name):
        p = _STATIC / name
        if p.is_file():
            return send_from_directory(_STATIC, name)
        return redirect("/")

    @app.post("/api/登录")
    @app.post("/api/login")
    @app.post("/api/auth/login")
    def api_登录():
        body = request.get_json(force=True, silent=True) or {}
        账号 = str(body.get("账号") or body.get("username") or body.get("user") or body.get("account") or "")
        密码 = str(body.get("密码") or body.get("password") or "")
        if 会话.校验登录(账号, 密码):
            会话.写入会话(账号)
            return jsonify({"ok": True, "用户": 账号})
        return jsonify({"ok": False, "错误": "账号或密码不对", "error": "invalid credentials"}), 401

    @app.post("/api/登出")
    @app.post("/api/logout")
    def api_登出():
        会话.登出()
        return jsonify({"ok": True})

    @app.get("/api/概览")
    @app.get("/api/overview")
    @app.get("/api/stats")
    def api_概览():
        return jsonify(签名目录.概览())

    @app.get("/api/仓情")
    def api_仓情():
        return jsonify(说明.仓情())

    @app.get("/api/签名规")
    def api_签名规_get():
        return jsonify(签名目录.签名规())

    @app.post("/api/签名规")
    def api_签名规_post():
        body = request.get_json(force=True, silent=True) or {}
        try:
            return jsonify(签名目录.改签名规(body))
        except ValueError as e:
            return jsonify({"错误": str(e), "error": str(e), "message": str(e)}), 400

    @app.get("/api/棚期")
    def api_棚期_get():
        key = (
            request.args.get("棚期键")
            or request.args.get("key")
            or request.args.get("window_key")
            or request.args.get("shed_key")
        )
        if request.args.get("列表") in ("1", "true", "True"):
            return jsonify({"棚期": 棚期.列表棚期()})
        return jsonify(棚期.棚期(key) if key else 棚期.当前棚期())

    @app.post("/api/棚期")
    def api_棚期_post():
        body = request.get_json(force=True, silent=True) or {}
        try:
            return jsonify(棚期.保存棚期(body))
        except 棚期.棚期争用错误 as e:
            return jsonify({
                "错误": str(e),
                "error": str(e),
                "message": str(e),
                "code": "棚期争用",
                "error_code": "QUIET_SHED_CONFLICT",
                "type": "QuietShedConflict",
                "conflict": True,
            }), 409
        except ValueError as e:
            return jsonify({"错误": str(e), "error": str(e), "message": str(e)}), 400

    @app.get("/api/quiet-shed")
    def api_quiet_shed_get():
        return api_棚期_get()

    @app.post("/api/quiet-shed")
    def api_quiet_shed_post():
        return api_棚期_post()

    @app.get("/api/quiet-shed/window")
    def api_quiet_shed_window_get():
        return api_棚期_get()

    @app.post("/api/quiet-shed/window")
    def api_quiet_shed_window_post():
        return api_棚期_post()

    @app.post("/api/quiet-shed/open")
    def api_quiet_shed_open():
        return api_棚期开棚()

    @app.post("/api/quiet-shed/close")
    def api_quiet_shed_close():
        return api_棚期关棚()

    @app.get("/api/quiet-shed/windows")
    def api_quiet_shed_windows_list():
        rows = 棚期.列表棚期()
        return jsonify({"windows": rows, "棚期": rows, "items": rows, "count": len(rows)})

    @app.post("/api/quiet-shed/windows")
    def api_quiet_shed_windows_save():
        return api_棚期_post()

    @app.get("/api/quiet-shed/current")
    @app.get("/api/quiet-shed/status")
    @app.get("/api/quiet-shed/config")
    @app.get("/api/quiet-shed/settings")
    def api_quiet_shed_current_alias():
        return api_棚期_get()

    @app.get("/api/shed")
    @app.get("/api/shed/window")
    @app.get("/api/shed/current")
    def api_shed_get():
        return api_棚期_get()

    @app.post("/api/shed")
    @app.post("/api/shed/window")
    def api_shed_post():
        return api_棚期_post()

    @app.post("/api/shed/open")
    def api_shed_open():
        return api_棚期开棚()

    @app.post("/api/shed/close")
    def api_shed_close():
        return api_棚期关棚()

    @app.get("/api/棚期/列表")
    def api_棚期列表():
        return jsonify({"棚期": 棚期.列表棚期()})

    @app.get("/api/棚期/持有")
    def api_棚期持有():
        key = (
            request.args.get("棚期键")
            or request.args.get("key")
            or request.args.get("window_key")
            or request.args.get("shed_key")
        )
        rows = 棚期.持有列表(key)
        return jsonify({"持有": rows, "holds": rows, "items": rows, "count": len(rows)})

    @app.get("/api/棚期/归档")
    def api_棚期归档():
        key = (
            request.args.get("棚期键")
            or request.args.get("key")
            or request.args.get("window_key")
            or request.args.get("shed_key")
        )
        rows = 棚期.归档列表(key)
        return jsonify({"归档": rows, "archives": rows, "items": rows, "count": len(rows)})

    @app.get("/api/quiet-shed/archives")
    @app.get("/api/shed/archives")
    @app.get("/api/archives")
    def api_quiet_shed_archives():
        return api_棚期归档()

    @app.get("/api/archive")
    def api_quiet_shed_archive_singular():
        return api_棚期归档()

    @app.post("/api/棚期/开棚")
    def api_棚期开棚():
        body = request.get_json(force=True, silent=True) or {}
        try:
            return jsonify(棚期.开棚(body))
        except 棚期.棚期争用错误 as e:
            return jsonify({
                "错误": str(e),
                "error": str(e),
                "message": str(e),
                "code": "棚期争用",
                "error_code": "QUIET_SHED_CONFLICT",
                "type": "QuietShedConflict",
                "conflict": True,
            }), 409
        except ValueError as e:
            return jsonify({"错误": str(e), "error": str(e), "message": str(e)}), 400

    @app.post("/api/棚期/关棚")
    def api_棚期关棚():
        body = request.get_json(force=True, silent=True) or {}
        key = body.get("棚期键") or body.get("key") or body.get("window_key") or body.get("shed_key")
        if not key:
            key = 棚期.当前棚期().get("棚期键") or "default"
        try:
            return jsonify(棚期.关棚(key, body))
        except 棚期.棚期争用错误 as e:
            return jsonify({
                "错误": str(e),
                "error": str(e),
                "message": str(e),
                "code": "棚期争用",
                "error_code": "QUIET_SHED_CONFLICT",
                "type": "QuietShedConflict",
                "conflict": True,
            }), 409
        except ValueError as e:
            return jsonify({"错误": str(e), "error": str(e), "message": str(e)}), 400

    @app.post("/api/棚期/复现夹具")
    def api_棚期复现夹具():
        return jsonify(棚期.复现棚期正中待投())

    @app.post("/api/quiet-shed/reproduce")
    def api_quiet_shed_reproduce():
        return api_棚期复现夹具()

    @app.post("/api/quiet-shed/fixture")
    def api_quiet_shed_fixture():
        return api_棚期复现夹具()

    @app.post("/api/shed/reproduce")
    def api_shed_reproduce():
        return api_棚期复现夹具()

    @app.get("/api/quiet-shed/holds")
    @app.get("/api/shed/holds")
    @app.get("/api/hold")
    def api_quiet_shed_holds():
        return api_棚期持有()

    @app.get("/api/holds")
    def api_holds():
        return api_棚期持有()

    @app.get("/api/事件")
    @app.get("/api/events")
    def api_事件():
        return jsonify(签名目录.事件列表())

    @app.get("/api/事件/<eid>")
    @app.get("/api/events/<eid>")
    def api_事件一条(eid):
        row = 签名目录.事件一条(eid)
        if not row:
            return jsonify({"错误": "无此事件", "error": "event not found", "message": "无此事件"}), 404
        return jsonify(row)

    @app.post("/api/事件/入队")
    @app.post("/api/events")
    @app.post("/api/event")
    @app.post("/api/events/enqueue")
    def api_入队():
        body = request.get_json(force=True, silent=True) or {}
        try:
            return jsonify(入队.建事件(body))
        except ValueError as e:
            return jsonify({"错误": str(e), "error": str(e), "message": str(e)}), 400

    @app.get("/api/投递")
    @app.get("/api/deliveries")
    @app.get("/api/delivery")
    @app.get("/api/attempts")
    @app.get("/api/delivery-attempts")
    def api_投递列表():
        return jsonify(签名目录.投递列表())

    @app.post("/api/投递")
    @app.post("/api/deliver")
    @app.post("/api/delivery")
    def api_投递():
        body = request.get_json(force=True, silent=True) or {}
        event_id = body.get("事件号") or body.get("event_id") or body.get("id")
        if not event_id:
            return jsonify({"错误": "须提供事件号/event_id"}), 400
        try:
            return jsonify(投递.投递一次(event_id, bool(body.get("强制失败") or body.get("force_fail"))))
        except (KeyError, ValueError) as e:
            return jsonify({"错误": str(e), "error": str(e), "message": str(e)}), 400

    @app.post("/api/投递/批量重试")
    @app.post("/api/deliveries/retry-batch")
    @app.post("/api/deliveries/batch-retry")
    @app.post("/api/retry/batch")
    def api_批量重试():
        return jsonify(重试.批量重试待投())

    @app.get("/api/死信")
    @app.get("/api/dead-letters")
    @app.get("/api/dead_letters")
    @app.get("/api/deadletter")
    def api_死信():
        return jsonify(签名目录.死信列表())

    @app.post("/api/死信/重投")
    @app.post("/api/dead-letters/retry")
    @app.post("/api/dead-letters/redeliver")
    @app.post("/api/dead_letters/retry")
    @app.post("/api/dead-letter/retry")
    @app.post("/api/dead-letters/<eid>/retry")
    def api_死信重投(eid: str | None = None):
        body = request.get_json(force=True, silent=True) or {}
        event_id = eid or body.get("事件号") or body.get("event_id") or body.get("id")
        if not event_id:
            return jsonify({"错误": "须提供事件号/event_id"}), 400
        try:
            return jsonify(死信.重投(event_id))
        except (KeyError, ValueError) as e:
            return jsonify({"错误": str(e), "error": str(e), "message": str(e)}), 400

    @app.post("/api/死信/作废")
    @app.post("/api/dead-letters/void")
    @app.post("/api/dead-letters/<eid>/void")
    def api_死信作废(eid: str | None = None):
        body = request.get_json(force=True, silent=True) or {}
        event_id = eid or body.get("事件号") or body.get("event_id") or body.get("id")
        if not event_id:
            return jsonify({"错误": "须提供事件号/event_id"}), 400
        try:
            reason = body.get("原因") or body.get("reason") or "人工作废"
            return jsonify(死信.作废(event_id, reason))
        except (KeyError, ValueError) as e:
            return jsonify({"错误": str(e), "error": str(e), "message": str(e)}), 400

    @app.get("/api/端点")
    @app.get("/api/endpoints")
    def api_端点():
        return jsonify(签名目录.端点列表())

    @app.post("/api/端点")
    @app.post("/api/endpoints")
    def api_端点登记():
        body = request.get_json(force=True, silent=True) or {}
        try:
            return jsonify(端点.登记(body))
        except ValueError as e:
            return jsonify({"错误": str(e), "error": str(e), "message": str(e)}), 400

    @app.post("/api/端点/启用")
    @app.post("/api/endpoints/enable")
    @app.post("/api/endpoints/disable")
    def api_端点启用():
        body = request.get_json(force=True, silent=True) or {}
        endpoint_key = body.get("端点键") or body.get("endpoint_key") or body.get("endpointKey") or body.get("key")
        enabled = body.get("启用", body.get("enabled", body.get("is_enabled", True)))
        if isinstance(enabled, str):
            enabled = enabled.strip().lower() not in ("0", "false", "no", "off", "否", "")
        if request.path.endswith("/disable"):
            enabled = False
        try:
            return jsonify(端点.改启用(endpoint_key, bool(enabled)))
        except (KeyError, ValueError) as e:
            return jsonify({"错误": str(e), "error": str(e), "message": str(e)}), 400

    @app.get("/api/互证")
    def api_互证列表():
        return jsonify(签名目录.互证列表())

    @app.post("/api/互证/跑")
    def api_互证跑():
        return jsonify(互证.跑一次())

    @app.post("/api/对账")
    def api_对账跑():
        return jsonify(互证.跑一次())

    @app.post("/api/对账/跑")
    def api_对账跑显式():
        return jsonify(互证.跑一次())

    @app.route("/api/reconcile", methods=["GET", "POST"])
    @app.route("/api/quiet-shed/reconcile", methods=["GET", "POST"])
    @app.route("/api/quiet-shed/reconciliation", methods=["GET", "POST"])
    @app.post("/api/quiet-shed/reconciliation/run")
    @app.route("/api/shed/reconcile", methods=["GET", "POST"])
    def api_reconcile():
        return jsonify(互证.跑一次())

    @app.post("/api/reconciliation/run")
    def api_reconciliation_run():
        return jsonify(互证.跑一次())

    @app.get("/api/对账")
    def api_对账列表():
        return jsonify(签名目录.互证列表())

    @app.get("/api/夹具")
    @app.get("/api/fixtures")
    def api_夹具():
        return jsonify(夹具.列表())

    @app.post("/api/夹具入队/<name>")
    @app.post("/api/fixtures/<name>/enqueue")
    def api_夹具入队(name):
        try:
            体 = 夹具.读取(name)
            棚期配置 = 棚期.应用夹具棚期(体.get("棚期"))
            out = [入队.建事件(item) for item in 体.get("事件", [])]
            return jsonify({"入队": out, "棚期": 棚期配置})
        except FileNotFoundError:
            return jsonify({"错误": name}), 404
        except ValueError as e:
            return jsonify({"错误": str(e), "error": str(e), "message": str(e)}), 400

    @app.get("/api/空桩")
    def api_空桩():
        root = Path(__file__).resolve().parent / "modules"
        out = []
        if root.is_dir():
            for p in sorted(root.iterdir()):
                if p.is_dir() and (p / "__init__.py").is_file():
                    out.append(p.name)
        return jsonify({"空桩": out, "条数": len(out)})

    with app.app_context():
        seed.初始化库()
    return app
