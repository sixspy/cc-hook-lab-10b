"""Top-level compatibility shim for English imports."""
from app.services.quiet_shed import *  # noqa: F401,F403
from app.services.quiet_shed import __all__  # noqa: F401
from app.services import quiet_shed as _service

QuietShed = _service.QuietShed
