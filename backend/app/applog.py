"""平台自身运行日志：内存队列 + 后台线程批量写 SQLite，按保留策略自动清理。

只记录平台运行/操作日志（HTTP 请求、业务操作、未处理异常、系统事件），
与自动化脚本执行日志（runs.logs，pytest 输出）无关。
"""
import queue
import threading
import time
from datetime import datetime

from . import db

RETAIN_DAYS = 30
RETAIN_MAX = 50000
BATCH = 50
FLUSH_SEC = 0.5
PRUNE_INTERVAL = 3600

SENSITIVE_KEYS = {"password", "token", "storagestate", "state", "secret", "authorization", "cookie", "set-cookie"}

_queue = queue.Queue(maxsize=5000)
_lock = threading.Lock()
_writer = None
_last_prune = 0.0


def _now():
    return datetime.now().astimezone().isoformat(timespec="seconds")


def _clean(obj, depth=0):
    if depth > 4:
        return "…"
    if isinstance(obj, dict):
        return {
            k: "(masked)" if str(k).lower() in SENSITIVE_KEYS else _clean(v, depth + 1)
            for k, v in obj.items()
        }
    if isinstance(obj, (list, tuple)):
        return [_clean(x, depth + 1) for x in obj[:50]]
    if obj is None or isinstance(obj, (bool, int, float)):
        return obj
    return str(obj)[:300]


def record(action, message="", level="info", category="action", detail=None,
           status=None, duration_ms=None, env_id=None, case_id=None, run_id=None):
    """记一条平台日志。任何异常都吞掉，不能影响业务请求。"""
    try:
        _queue.put_nowait({
            "ts": _now(),
            "level": level,
            "category": category,
            "action": action,
            "message": (message or "")[:1000],
            "detail": _clean(detail) if detail is not None else None,
            "status": status,
            "durationMs": duration_ms,
            "envId": env_id,
            "caseId": case_id,
            "runId": run_id,
        })
    except Exception:
        pass
    _ensure_writer()


def _ensure_writer():
    global _writer
    with _lock:
        if _writer and _writer.is_alive():
            return
        _writer = threading.Thread(target=_loop, name="applog-writer", daemon=True)
        _writer.start()


def _loop():
    global _last_prune
    while True:
        try:
            first = _queue.get(timeout=FLUSH_SEC)
        except queue.Empty:
            first = None
        batch = [first] if first else []
        while len(batch) < BATCH:
            try:
                batch.append(_queue.get_nowait())
            except queue.Empty:
                break
        if batch:
            try:
                db.insert_app_logs(batch)
            except Exception:
                pass
        now = time.time()
        if now - _last_prune > PRUNE_INTERVAL:
            _last_prune = now
            try:
                db.prune_app_logs(RETAIN_DAYS, RETAIN_MAX)
            except Exception:
                pass


def flush(timeout=2.0):
    """尽量把队列写完（验证/测试用）。"""
    deadline = time.time() + timeout
    while not _queue.empty() and time.time() < deadline:
        time.sleep(0.05)
