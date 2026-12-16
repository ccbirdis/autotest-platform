"""页面关掉就退出服务：只有 start-quiet.cmd 启动时启用（UIA_EXIT_ON_NO_CLIENT=1）。"""
import os
import threading
import time

_enabled = os.environ.get("UIA_EXIT_ON_NO_CLIENT") == "1"
_bye_grace = float(os.environ.get("UIA_IDLE_EXIT_SECONDS", "8"))
_hard_idle = float(os.environ.get("UIA_IDLE_HARD_SECONDS", "120"))

_started_at = time.time()
_last_seen = 0.0
_deadline = 0.0
_lock = threading.Lock()
_thread = None


def ping():
    global _last_seen, _deadline
    with _lock:
        _last_seen = time.time()
        _deadline = 0.0
    return {"ok": True}


def bye():
    global _deadline
    with _lock:
        _deadline = time.time() + _bye_grace
    return {"ok": True}


def _watch():
    while True:
        time.sleep(2)
        now = time.time()
        with _lock:
            deadline = _deadline
            last = _last_seen
        if not _enabled:
            continue
        if deadline and now > deadline and last < deadline:
            os._exit(0)
        if not last and now - _started_at > _hard_idle:
            os._exit(0)
        if last and now - last > _hard_idle:
            os._exit(0)


def start():
    global _thread
    if not _enabled or _thread:
        return
    _thread = threading.Thread(target=_watch, daemon=True)
    _thread.start()
