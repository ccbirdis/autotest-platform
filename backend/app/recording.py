import json
import os
import re
import threading
import time
import uuid
from datetime import datetime

from .recorder_js import RECORDER_JS

PROFILE_ROOT = os.path.join(os.path.expanduser("~"), ".uia-recorder-profiles")
BROWSERS_PATH = os.environ.get("PLAYWRIGHT_BROWSERS_PATH") or r"D:\Test\ms-playwright"
os.environ.setdefault("PLAYWRIGHT_BROWSERS_PATH", BROWSERS_PATH)

_sessions = {}
_lock = threading.Lock()


def _now():
    return datetime.now().astimezone().isoformat(timespec="seconds")


def _slug(name, sid):
    s = re.sub(r"[^a-zA-Z0-9]+", "_", (name or "")).strip("_").lower()
    if len(s) < 3 or not re.search(r"[a-z]", s):
        s = f"recorded_{sid[:6]}"
    return s[:40]


def _q(value):
    """Python 字符串字面量，保证中文和引号安全。"""
    return json.dumps(value, ensure_ascii=False)


def _scope_expr(scope, page="page"):
    if not scope:
        return None
    kind = scope.get("kind")
    if kind == "row":
        return f'{page}.locator(".el-table__body tr").filter(has_text={_q(scope.get("text", ""))}).first'
    if kind == "dialog":
        return f'{page}.locator(".el-dialog:visible, [role=dialog]:visible").last'
    if kind == "drawer":
        return f'{page}.locator(".el-drawer:visible").last'
    return None


def _loc_expr(sel, base="page"):
    """结构化 selector → python locator 表达式。"""
    sel = sel or {}
    engine = sel.get("engine")
    args = sel.get("args") or {}
    first = "" if sel.get("nth") is not None else ".first"

    if engine == "testid":
        expr = f'{base}.get_by_test_id({_q(args.get("value", ""))})'
    elif engine == "role":
        if args.get("name"):
            expr = f'{base}.get_by_role({_q(args.get("role", ""))}, name={_q(args["name"])}){first}'
        else:
            expr = f'{base}.get_by_role({_q(args.get("role", ""))}){first}'
    elif engine == "placeholder":
        expr = f'{base}.get_by_placeholder({_q(args.get("value", ""))})'
    elif engine == "label":
        expr = f'{base}.get_by_label({_q(args.get("value", ""))}){first}'
    elif engine == "alt":
        expr = f'{base}.get_by_alt_text({_q(args.get("value", ""))}){first}'
    elif engine == "text":
        exact = "True" if args.get("exact", True) else "False"
        expr = f'{base}.get_by_text({_q(args.get("value", ""))}, exact={exact}){first}'
    elif engine == "title":
        expr = f'{base}.get_by_title({_q(args.get("value", ""))}){first}'
    else:
        expr = f'{base}.locator({_q(args.get("value") or "body")})'

    if sel.get("nth") is not None:
        expr += f'.nth({int(sel["nth"])})'
    return expr


def _legacy_selector(a):
    if a.get("testid"):
        return {"engine": "testid", "args": {"value": a["testid"]}}
    if a.get("placeholder"):
        return {"engine": "placeholder", "args": {"value": a["placeholder"]}}
    role = a.get("role")
    if role and a.get("name"):
        return {"engine": "role", "args": {"role": role, "name": a["name"]}}
    if a.get("text") or a.get("name"):
        return {"engine": "text", "args": {"value": a.get("text") or a.get("name"), "exact": True}}
    return {"engine": "css", "args": {"value": a.get("css") or "body"}}


def _locator(a, page="page"):
    scope = _scope_expr(a.get("scope"), page)
    sel = a.get("selector") or _legacy_selector(a)
    # 绝对路径（body/html 开头）不能挂在作用域后面
    value = str((sel.get("args") or {}).get("value") or "")
    if sel.get("engine") == "css" and (value.startswith("body") or value.startswith("html")):
        scope = None
    return _loc_expr(sel, scope or page)


def _value_expr(value, env):
    for v in env.get("variables") or []:
        if v.get("key") and str(v.get("value", "")) == str(value):
            return f'env_vars[{_q(v["key"])}]'
    return _q(value)


def _step_label(a):
    sel = a.get("selector") or {}
    args = sel.get("args") or {}
    bits = [str(a.get("type") or "")]
    if sel.get("engine"):
        bits.append(f"{sel['engine']}:{args.get('value') or args.get('name') or args.get('role') or ''}")
    if a.get("value"):
        bits.append(f"= {a['value']}")
    pos = a.get("position")
    if isinstance(pos, dict) and pos.get("x") is not None:
        bits.append(f"@({pos['x']},{pos['y']})")
    return " ".join(b for b in bits if b).strip()[:80]


def _generate(actions, env, name, sid):
    lines = ["page.goto(app_url)"]
    prev = None
    steps = 0

    for a in actions:
        mark = len(lines)
        kind = a.get("type")
        low = (a.get("score") or 0) >= 10000000
        note = "  # 低置信定位：页面结构变化可能失效" if low else ""
        if kind == "click":
            if (
                prev
                and prev.get("type") == "click"
                and prev.get("selector") == a.get("selector")
                and prev.get("position") == a.get("position")
                and not a.get("assert")
            ):
                continue
            pos = a.get("position")
            if isinstance(pos, dict) and pos.get("x") is not None and pos.get("y") is not None:
                line = f'{_locator(a)}.click(position={{"x": {int(pos["x"])}, "y": {int(pos["y"])}}}){note}'
                # 地图/画布连点多次，只留最后一次落点
                if prev and prev.get("type") == "click" and prev.get("position") and prev.get("selector") == a.get("selector"):
                    lines[-1] = line
                else:
                    lines.append(line)
            else:
                lines.append(f"{_locator(a)}.click(){note}")
        elif kind == "fill":
            same = prev and prev.get("type") == "fill" and prev.get("selector") == a.get("selector")
            if same and prev.get("value") == a.get("value"):
                continue
            line = f"{_locator(a)}.fill({_value_expr(a.get('value', ''), env)}){note}"
            # 边打边落步会留下半截值，同一输入框只保留最后一次
            if same:
                lines[-1] = line
            else:
                lines.append(line)
        elif kind == "select":
            if prev and prev.get("type") == "select" and prev.get("selector") == a.get("selector"):
                if prev.get("value") == a.get("value"):
                    continue
                lines.pop()
            label = a.get("label") or ""
            arg = f"label={_q(label)}" if label else f"value={_q(a.get('value', ''))}"
            lines.append(f"{_locator(a)}.select_option({arg}){note}")
        elif kind == "press":
            lines.append(f"{_locator(a)}.press({_q(a.get('key', 'Enter'))}){note}")

        assertion = a.get("assert") or {}
        if assertion.get("kind") == "visible":
            lines.append(f"expect({_locator(a)}).to_be_visible(){note}")
        elif assertion.get("kind") == "text":
            lines.append(f"expect({_locator(a)}).to_have_text({_q(str(assertion.get('value', '')))}){note}")
        if len(lines) > mark:
            steps += 1
            label = _step_label(a).replace('"', "'")
            lines.insert(mark, 'print("__UIA_STEP__ ' + str(steps) + ' ' + label + '", flush=True)')
        prev = a

    if steps:
        lines.insert(1, 'print("__UIA_STEPS__ ' + str(steps) + '", flush=True)')
    if any(a.get("type") == "fill" for a in actions):
        lines.append('# 把这次新建的数据留给后续用例：用例签名加 vars 参数，然后 vars.set("site_name", 值)')

    body = "\n".join(f"    {ln}" for ln in lines)
    head = "from playwright.sync_api import expect\n\n\n"
    return f"{head}def test_{_slug(name, sid)}(page, app_url):\n{body}\n"


def generate(actions, env, name="preview", sid="preview"):
    """由步骤数据生成脚本（录制结束与步骤编辑共用）。"""
    return _generate(actions or [], env or {"variables": []}, name or "preview", sid or "preview")


def _on_action(session, _source, action):
    if not isinstance(action, dict):
        return
    with _lock:
        session["actions"].append(action)


def _serve(session):
    from playwright.sync_api import sync_playwright

    env = session["env"]
    actions = session["actions"]
    try:
        with sync_playwright() as p:
            profile = os.path.join(PROFILE_ROOT, f"profile-{env['id']}")
            os.makedirs(profile, exist_ok=True)
            ctx = p.chromium.launch_persistent_context(profile, headless=False, viewport={"width": 1440, "height": 900})
            session["ctx"] = ctx
            page = ctx.pages[0] if ctx.pages else ctx.new_page()
            session["page"] = page
            page.expose_binding("__uiaRecord", lambda source, action: _on_action(session, source, action))
            bindings = env.get("bindings") or []
            ctx.add_init_script(
                "window.__uiaBindings = " + json.dumps(bindings, ensure_ascii=False) + ";\n" + RECORDER_JS
            )
            page.goto(env["baseUrl"])

            while not session["stop"]:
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
        # 原始动作不做清洗，原样留档（后续可用于生成/断言/步骤级结果）
        session["rawActions"] = list(actions)
        session["code"] = _generate(actions, env, session["name"], session["sid"])
        session["status"] = "finished"


def start(env, name=None):
    with _lock:
        for s in _sessions.values():
            if s["status"] == "running" and s["env"]["id"] == env["id"]:
                return s["sid"]
        sid = uuid.uuid4().hex[:10]
        session = {
            "sid": sid,
            "env": env,
            "name": name,
            "actions": [],
            "rawActions": None,
            "status": "running",
            "code": None,
            "error": None,
            "stop": False,
            "startedAt": _now(),
        }
        _sessions[sid] = session
        t = threading.Thread(target=_serve, args=(session,), daemon=True)
        session["thread"] = t
        t.start()
        return sid


def get(sid):
    s = _sessions.get(sid)
    if not s:
        return {"sid": sid, "status": "finished", "count": 0, "code": None, "error": None, "expired": True}
    return {
        "sid": sid,
        "status": s["status"],
        "count": len(s["actions"]),
        "code": s["code"] if s["status"] == "finished" else None,
        "rawActions": list(s["actions"]) if s["status"] == "finished" else None,
        "error": s["error"],
        "startedAt": s["startedAt"],
    }


def stop(sid):
    s = _sessions.get(sid)
    if not s:
        return None
    if s["status"] == "running":
        s["stop"] = True
        s["thread"].join(timeout=25)
        if s["status"] == "running":
            s["status"] = "finished"
            s["rawActions"] = list(s["actions"])
            s["code"] = _generate(s["actions"], s["env"], s["name"], s["sid"])
    return {
        "sid": sid,
        "status": s["status"],
        "count": len(s["actions"]),
        "code": s["code"],
        "rawActions": list(s["actions"]),
        "error": s["error"],
    }
