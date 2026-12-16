"""元素捕获：弹出浏览器，点一下目标元素，返回可用的定位候选。"""
import json
import os
import threading
import time
import uuid

PROFILE_ROOT = os.path.join(os.path.expanduser("~"), ".uia-recorder-profiles")
BROWSERS_PATH = os.environ.get("PLAYWRIGHT_BROWSERS_PATH") or r"D:\Test\ms-playwright"
os.environ.setdefault("PLAYWRIGHT_BROWSERS_PATH", BROWSERS_PATH)

PICK_JS = r'''
(() => {
  if (window.__uiaPickInstalled) return;
  window.__uiaPickInstalled = true;
  const clean = (s) => (s || '').replace(/\s+/g, ' ').trim().slice(0, 60);
  const esc = (s) => (window.CSS && CSS.escape ? CSS.escape(s) : s);
  const roleOf = (el) => {
    const r = el.getAttribute('role');
    if (r) return r;
    const tag = el.tagName.toLowerCase();
    if (tag === 'input') return el.type === 'checkbox' ? 'checkbox' : 'textbox';
    if (tag === 'textarea') return 'textbox';
    if (tag === 'select') return 'combobox';
    if (tag === 'button') return 'button';
    if (tag === 'a') return 'link';
    return '';
  };
  const labelOf = (el) => {
    if (el.id) {
      const lbl = document.querySelector('label[for="' + esc(el.id) + '"]');
      if (lbl) return clean(lbl.innerText);
    }
    const wrap = el.closest('label');
    return wrap ? clean(wrap.innerText) : '';
  };
  const cssPath = (el) => {
    const parts = [];
    let cur = el;
    for (let i = 0; i < 4 && cur && cur.nodeType === 1; i++) {
      let seg = cur.tagName.toLowerCase();
      const cls = (typeof cur.className === 'string' ? cur.className : '').split(/\s+/).filter(Boolean).slice(0, 2);
      if (cls.length) seg += '.' + cls.map(esc).join('.');
      const parent = cur.parentElement;
      if (parent) {
        const same = Array.from(parent.children).filter((c) => c.tagName === cur.tagName);
        if (same.length > 1) seg += ':nth-of-type(' + (same.indexOf(cur) + 1) + ')';
      }
      parts.unshift(seg);
      if (cur.id === 'app' || cur === document.body) break;
      cur = parent;
    }
    return parts.join(' > ');
  };
  const candidates = (el) => {
    const out = [];
    const push = (strategy, value) => {
      if (!value) return;
      try {
        const hits = strategy === 'css' ? document.querySelectorAll(value)
          : strategy === 'placeholder' ? document.querySelectorAll('[placeholder="' + esc(value) + '"]')
          : strategy === 'testid' ? document.querySelectorAll('[data-testid="' + esc(value) + '"]')
          : null;
        if (hits && hits.length !== 1) return;
      } catch (e) {
        return;
      }
      out.push({ strategy, value });
    };
    push('testid', el.getAttribute('data-testid'));
    push('placeholder', el.getAttribute('placeholder'));
    push('label', labelOf(el));
    const role = roleOf(el);
    const name = clean(el.getAttribute('aria-label') || labelOf(el) || el.getAttribute('placeholder') || el.innerText);
    if (role && name) out.push({ strategy: 'role', value: role + '|' + name });
    if (!out.length) push('css', cssPath(el));
    return out;
  };
  const box = document.createElement('div');
  box.style.cssText = 'position:fixed;pointer-events:none;border:2px solid #1677ff;background:rgba(22,119,255,.12);z-index:2147483646;display:none';
  const hint = document.createElement('div');
  hint.textContent = '点击要绑定的元素（Esc 取消）';
  hint.style.cssText = 'position:fixed;top:12px;left:50%;transform:translateX(-50%);z-index:2147483647;background:#111827;color:#fff;padding:8px 12px;border-radius:8px;font:12px system-ui';
  const mount = () => {
    const root = document.body || document.documentElement;
    if (!root) return;
    root.appendChild(box);
    root.appendChild(hint);
  };
  if (document.body || document.documentElement) mount();
  else document.addEventListener('DOMContentLoaded', mount, { once: true });
  document.addEventListener('mousemove', (e) => {
    const el = e.target;
    if (!el || el.nodeType !== 1 || el === box || el === hint) return;
    const r = el.getBoundingClientRect();
    box.style.display = 'block';
    box.style.left = r.left + 'px';
    box.style.top = r.top + 'px';
    box.style.width = r.width + 'px';
    box.style.height = r.height + 'px';
  }, true);
  document.addEventListener('click', (e) => {
    e.preventDefault();
    e.stopPropagation();
    window.__uiaPick(JSON.stringify({ candidates: candidates(e.target) }));
    box.remove();
    hint.remove();
  }, true);
  document.addEventListener('keydown', (e) => {
    if (e.key === 'Escape') window.__uiaPick(JSON.stringify({ cancelled: true }));
  }, true);
})();
'''

_sessions = {}
_lock = threading.Lock()


def _serve(session):
    from playwright.sync_api import sync_playwright

    env = session["env"]
    try:
        with sync_playwright() as p:
            profile = os.path.join(PROFILE_ROOT, f"profile-{env['id']}")
            os.makedirs(profile, exist_ok=True)
            ctx = p.chromium.launch_persistent_context(profile, headless=False, viewport={"width": 1440, "height": 900})
            page = ctx.pages[0] if ctx.pages else ctx.new_page()

            def on_pick(_source, payload):
                try:
                    data = json.loads(payload) if isinstance(payload, str) else payload
                except ValueError:
                    data = {}
                session["result"] = data
                session["error"] = None if data.get("candidates") else (data.get("error") or "未获取到定位")
                session["done"] = True

            page.expose_binding("__uiaPick", on_pick)
            ctx.add_init_script(PICK_JS)
            page.goto(env["baseUrl"])

            while not session["done"] and not session["stop"]:
                time.sleep(0.3)
                try:
                    if page.is_closed():
                        break
                except Exception:
                    break
            try:
                ctx.close()
            except Exception:
                pass
    except Exception as e:
        session["error"] = str(e)
    finally:
        session["done"] = True
        try:
            result = session.get("result") or {}
            if result.get("candidates"):
                from . import applog
                applog.record(
                    "pick.finish",
                    f"元素捕获完成：{len(result['candidates'])} 个候选",
                    env_id=(env or {}).get("id"),
                    detail={"sid": session.get("sid"), "best": result["candidates"][0]},
                )
        except Exception:
            pass


def start(env):
    with _lock:
        for s in _sessions.values():
            if not s["done"] and s["env"]["id"] == env["id"]:
                return s["sid"]
        sid = uuid.uuid4().hex[:10]
        session = {"sid": sid, "env": env, "done": False, "stop": False, "result": None, "error": None}
        _sessions[sid] = session
        t = threading.Thread(target=_serve, args=(session,), daemon=True)
        session["thread"] = t
        t.start()
        return sid


def get(sid):
    s = _sessions.get(sid)
    if not s:
        return {"sid": sid, "done": True, "expired": True, "result": None, "error": "会话已失效"}
    result = s.get("result") or {}
    return {
        "sid": sid,
        "done": bool(s["done"]),
        "expired": False,
        "candidates": result.get("candidates") or [],
        "cancelled": bool(result.get("cancelled")),
        "error": s.get("error"),
    }


def cancel(sid):
    s = _sessions.get(sid)
    if not s:
        return {"ok": False}
    s["stop"] = True
    return {"ok": True}
