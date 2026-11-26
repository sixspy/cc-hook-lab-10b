"""Top-level Chinese compatibility shim for 棚期服务。"""
from app.services.棚期 import *  # noqa: F401,F403
from app.services import 棚期 as _service

棚期服务 = _service.棚期服务
棚期争用错误 = _service.棚期争用错误
