import os
import threading
import time
import uuid
from datetime import datetime

from . import db

PROFILE_ROOT = os.path.join(os.path.expanduser("~"), ".uia-recorder-profiles")
BROWSERS_PATH = os.environ.get("PLAYWRIGHT_BROWSERS_PATH") or r"D:\Test\ms-playwright"
os.environ.setdefault("PLAYWRIGHT_BROWSERS_PATH", BROWSERS_PATH)

_sessions = {}
_lock = threading.Lock()


def _now():
    return datetime.now().astimezone().isoformat(timespec="seconds")


def _serve(session):
    from playwright.sync_api import sync_playwright

    env = session["env"]
    try:
        with sync_playwright() as p:
            profile = os.path.join(PROFILE_ROOT, f"profile-{env['id']}")
            os.makedirs(profile, exist_ok=True)
            ctx = p.chromium.launch_persistent_context(profile, headless=False, viewport={"width": 1440, "height": 900})
            page = ctx.pages[0] if ctx.pages else ctx.new_page()
            page.goto(env["baseUrl"])

            while not session["save"] and not session["abort"]:
                time.sleep(0.3)
                try:
                    if page.is_closed():
                        session["closedByUser"] = True
                        break
                except Exception:
                    session["closedByUser"] = True
                    break

            if session["abort"]:
                session["status"] = "finished"
                return

            try:
                state = ctx.storage_state()
                db.set_env_state(env["id"], state)
                session["saved"] = True
                session["capturedAt"] = _now()
                session["cookieCount"] = len(state.get("cookies") or [])
            finally:
                try:
                    ctx.close()
                except Exception:
                    pass
    except Exception as e:
        session["error"] = str(e)
    finally:
        session["status"] = "finished"


def start(env):
    with _lock:
        for s in _sessions.values():
            if s["status"] == "running" and s["env"]["id"] == env["id"]:
                return s["sid"]
        sid = uuid.uuid4().hex[:10]
        session = {
            "sid": sid,
            "env": env,
        "status": "running",
        "save": False,
        "abort": False,
        "saved": False,
            "closedByUser": False,
            "error": None,
            "capturedAt": None,
            "cookieCount": 0,
        }
        _sessions[sid] = session
        t = threading.Thread(target=_serve, args=(session,), daemon=True)
        session["thread"] = t
        t.start()
        return sid


def get(sid):
    s = _sessions.get(sid)
    if not s:
        return {"sid": sid, "status": "finished", "saved": False, "closedByUser": False,
                "capturedAt": None, "cookieCount": 0, "error": None, "expired": True}
    return {
        "sid": sid,
        "status": s["status"],
        "saved": s["saved"],
        "closedByUser": s["closedByUser"],
        "capturedAt": s["capturedAt"],
        "cookieCount": s["cookieCount"],
        "error": s["error"],
    }


def abort(sid):
    s = _sessions.get(sid)
    if not s:
        return None
    if s["status"] == "running":
        s["abort"] = True
        s["thread"].join(timeout=15)
    return {"sid": sid, "status": s["status"], "saved": s["saved"]}


def save(sid):
    s = _sessions.get(sid)
    if not s:
        return None
    if s["status"] == "running":
        s["save"] = True
        s["thread"].join(timeout=25)
        if s["status"] == "running":
            s["status"] = "finished"
            if not s["saved"]:
                s["error"] = s["error"] or "保存超时，请重试"
    return get(sid)
