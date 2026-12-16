import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import uuid
import uuid
from datetime import datetime

from . import db

CONFTEST = '''import json
import os

import pytest


@pytest.fixture(scope="session")
def app_url():
    return os.environ["TEST_BASE_URL"].rstrip("/")


@pytest.fixture(scope="session")
def env_vars():
    return json.loads(os.environ.get("TEST_ENV_VARS", "{}"))


@pytest.fixture(scope="session")
def browser_context_args(browser_context_args):
    args = {**browser_context_args, "viewport": {"width": 1440, "height": 900}}
    state = os.environ.get("TEST_AUTH_STATE")
    if state and os.path.exists(state):
        args["storage_state"] = state
    return args


@pytest.fixture(scope="session")
def browser_type_launch_args(browser_type_launch_args):
    if os.environ.get("UIA_HEADED") == "1":
        return {**browser_type_launch_args, "headless": False,
                "slow_mo": int(os.environ.get("UIA_SLOWMO", "300"))}
    return browser_type_launch_args
'''

BROWSERS_PATH = os.environ.get("PLAYWRIGHT_BROWSERS_PATH") or r"D:\Test\ms-playwright"
CASE_TIMEOUT = int(os.environ.get("UIA_CASE_TIMEOUT", "600"))
SHOT_DIR = os.path.join(os.path.dirname(os.path.dirname(__file__)), "screenshots")
os.makedirs(SHOT_DIR, exist_ok=True)

SCREENSHOT_FIXTURE = '''


@pytest.fixture(autouse=True)
def _uia_screenshot(page, request):
    yield
    shot_dir = os.environ.get("UIA_SHOT_DIR")
    if not shot_dir:
        return
    shot_id = os.environ.get("UIA_SHOT_ID")
    if not shot_id:
        mapping = json.loads(os.environ.get("UIA_SHOT_IDS") or "{}")
        stem = request.node.nodeid.split("::")[0]
        if stem.endswith(".py"):
            stem = stem[:-3]
        shot_id = mapping.get(stem)
    if not shot_id:
        return
    try:
        page.wait_for_load_state("load", timeout=5000)
    except Exception:
        pass
    try:
        page.wait_for_timeout(int(os.environ.get("UIA_SHOT_SETTLE_MS", "600")))
    except Exception:
        pass
    try:
        os.makedirs(shot_dir, exist_ok=True)
        info = {"url": page.url, "title": page.title()}
        with open(os.path.join(shot_dir, shot_id + ".json"), "w", encoding="utf-8") as f:
            json.dump(info, f, ensure_ascii=False)
        page.screenshot(path=os.path.join(shot_dir, shot_id + ".png"))
    except Exception:
        pass
'''

_lock = threading.Lock()
_runs = {}
_threads = {}


def _now():
    return datetime.now().astimezone().isoformat(timespec="seconds")


def _vars_text(env):
    parts = [f"{v['key']}={'(******)' if v.get('secret') else v.get('value', '')}" for v in env.get("variables") or [] if v.get("key")]
    return ", ".join(parts) or "无"


def _append(run, level, msg):
    run["logs"].append({"level": level, "msg": msg, "time": _now()})
    db.save_run(run)


def _kill(run):
    proc = run.get("proc")
    if not proc or proc.poll() is not None:
        return
    if os.name == "nt":
        subprocess.run(["taskkill", "/F", "/T", "/PID", str(proc.pid)], capture_output=True)
    else:
        proc.kill()


def _shot_base(case_name, run_id):
    safe = re.sub(r'[\\/:*?"<>|\s]+', "_", case_name or "case").strip("_")
    return f"{safe[:60]}__{run_id}"


def _attach_screenshot(run):
    name = _shot_base(run.get("caseName"), run["id"])
    png = os.path.join(SHOT_DIR, name + ".png")
    if not os.path.exists(png):
        return
    run["screenshot"] = name + ".png"
    meta = os.path.join(SHOT_DIR, name + ".json")
    try:
        with open(meta, encoding="utf-8") as f:
            info = json.load(f)
        _append(run, "i", f"截图页面：{info.get('title') or '-'} | {info.get('url') or '-'}")
    except Exception:
        pass
    try:
        os.remove(meta)
    except OSError:
        pass
    db.save_run(run)



_PLACEHOLDER_RULES = (
    ("{{ts}}", lambda: datetime.now().strftime("%Y%m%d%H%M%S")),
    ("{{date}}", lambda: datetime.now().strftime("%Y%m%d")),
    ("{{rand}}", lambda: uuid.uuid4().hex[:6]),
    ("{{uuid}}", lambda: uuid.uuid4().hex[:8]),
)


def _expand_placeholders(code, extra=None):
    """先替换环境数据变量（{{key}}），再替换内置占位符。"""
    for key, value in sorted((extra or {}).items(), key=lambda kv: -len(kv[0])):
        code = code.replace("{{" + key + "}}", str(value))
    for token, maker in _PLACEHOLDER_RULES:
        if token in code:
            code = code.replace(token, maker())
    return code


def _resolve_data_vars(env):
    """按环境配置的数据变量取本次的值（seq 递增 / list 轮换 / rand）。"""
    values = dict(db.get_runvars(env["id"]))
    for v in env.get("dataVars") or []:
        key = v.get("key")
        if not key:
            continue
        value = db.next_var_value(env["id"], key)
        if value is not None:
            values[key] = value
    return values


def _vars_file(env):
    path = os.path.join(tempfile.mkdtemp(prefix="uia-vars-"), "vars.json")
    with open(path, "w", encoding="utf-8") as f:
        json.dump(db.get_runvars(env["id"]), f, ensure_ascii=False)
    return path


def _sync_runvars(env, path, run=None):
    try:
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
    except (OSError, ValueError):
        return
    if not isinstance(data, dict) or not data:
        return
    db.merge_runvars(env["id"], data)
    if run is not None:
        _append(run, "i", "数据变量(记录)：" + ", ".join(f"{k}={v}" for k, v in data.items()))


def _mark_step(run, seq, label):
    steps = run.setdefault("steps", [])
    for s in steps:
        if s["status"] == "running" and s["seq"] != seq:
            s["status"] = "passed"
    current = next((s for s in steps if s["seq"] == seq), None)
    if current is None:
        steps.append({"seq": seq, "label": label, "status": "running"})
        steps.sort(key=lambda s: s["seq"])
    else:
        current["label"] = label
        current["status"] = "running"


def _finalize_steps(run, code):
    steps = run.get("steps") or []
    if not steps:
        return
    steps.sort(key=lambda s: s["seq"])
    if code == 0 and not run.get("canceled") and not run.get("timedOut"):
        for s in steps:
            s["status"] = "passed"
        return
    failed = False
    for s in steps:
        if s["status"] in ("running", "pending"):
            s["status"] = "failed" if not failed else "skipped"
            failed = True
    if not failed:
        steps[0]["status"] = "failed"


def _exec_one(run, case, env, state_path=None, visual=False, slowmo=300, vars_path=None):
    workdir = tempfile.mkdtemp(prefix="uia-case-")
    data_values = _resolve_data_vars(env)
    if data_values:
        _append(run, "i", "数据变量：" + ", ".join(f"{k}={v}" for k, v in data_values.items()))
    src_file = case.get("file")
    src_path = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "cases", src_file) if src_file else None
    with open(os.path.join(workdir, "test_case.py"), "w", encoding="utf-8") as f:
        if src_path and os.path.exists(src_path):
            with open(src_path, encoding="utf-8") as src:
                f.write(_expand_placeholders(src.read(), data_values))
        else:
            f.write(_expand_placeholders(case["code"] or "", data_values))
    with open(os.path.join(workdir, "conftest.py"), "w", encoding="utf-8") as f:
        f.write(CONFTEST + SCREENSHOT_FIXTURE + VARS_FIXTURE)

    try:
        with open(os.path.join(workdir, "test_case.py"), encoding="utf-8") as f:
            if "{{" in f.read():
                _append(run, "warn", "存在未解析的占位符（变量未在当前环境配置？），用例可能按字面量执行")
    except OSError:
        pass

    child_env = os.environ.copy()
    child_env["TEST_BASE_URL"] = env.get("baseUrl") or ""
    env_map = {v["key"]: v.get("value") for v in env.get("variables") or [] if v.get("key")}
    env_map.update(data_values)
    child_env["TEST_ENV_VARS"] = json.dumps(env_map, ensure_ascii=False)
    child_env["PLAYWRIGHT_BROWSERS_PATH"] = BROWSERS_PATH
    child_env["PYTHONIOENCODING"] = "utf-8"
    child_env["UIA_SHOT_DIR"] = SHOT_DIR
    child_env["UIA_SHOT_ID"] = _shot_base(case["name"], run["id"])
    if visual:
        child_env["UIA_HEADED"] = "1"
        child_env["UIA_SLOWMO"] = str(slowmo)
    if state_path:
        child_env["TEST_AUTH_STATE"] = state_path
    if vars_path:
        child_env["UIA_VARS_FILE"] = vars_path

    started = time.monotonic()
    proc = subprocess.Popen(
        [sys.executable, "-m", "pytest", "test_case.py", "-v", "-s", "--tb=short", "-p", "no:cacheprovider"],
        cwd=workdir,
        env=child_env,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        encoding="utf-8",
        errors="replace",
        bufsize=1,
    )
    run["proc"] = proc

    watchdog = threading.Timer(CASE_TIMEOUT * (3 if visual else 1), lambda: _on_timeout(run))
    watchdog.daemon = True
    watchdog.start()

    for line in proc.stdout:
        line = line.rstrip()
        total = STEP_TOTAL_RE.search(line)
        if total:
            n = int(total.group(1))
            run["steps"] = [{"seq": i, "label": "", "status": "pending"} for i in range(1, n + 1)]
            continue
        step = STEP_RE.search(line)
        if step:
            _mark_step(run, int(step.group(1)), step.group(2).strip())
            _append(run, "i", f"步骤 {step.group(1)}：{step.group(2).strip()}")
            continue
        if line:
            _append(run, "i", line)
    code = proc.wait()
    watchdog.cancel()
    run["exitCode"] = code
    run["duration"] = round(time.monotonic() - started, 1)

    if run.get("canceled"):
        run["status"] = "canceled"
    elif run.get("timedOut"):
        run["status"] = "failed"
        _append(run, "err", f"执行超时（>{CASE_TIMEOUT}s），已强制结束")
    else:
        run["status"] = "passed" if code == 0 else "failed"
    _finalize_steps(run, code)
    _append(run, "ok" if code == 0 else "err", f"退出码 {code}，耗时 {run['duration']}s")
    _attach_screenshot(run)
    shutil.rmtree(workdir, ignore_errors=True)


def _on_timeout(run):
    if run.get("status") != "running":
        return
    run["timedOut"] = True
    proc = run.get("proc")
    if not proc or proc.poll() is not None:
        return
    _kill(run)


def _write_state(env):
    state = env.get("storageState")
    if not state:
        return None
    keys = set(env.get("clearKeys") or [])
    if keys:
        state = json.loads(json.dumps(state))
        for origin in state.get("origins") or []:
            origin["localStorage"] = [x for x in origin.get("localStorage") or [] if x.get("name") not in keys]
    handle = tempfile.NamedTemporaryFile("w", suffix="-state.json", prefix="uia-", delete=False, encoding="utf-8")
    json.dump(state, handle, ensure_ascii=False)
    handle.close()
    return handle.name


def _exec_sequence(jobs, env, batch_id, scenario_name, visual=False, slowmo=300):
    canceled = False
    state_path = _write_state(env)
    vars_path = _vars_file(env)

    for index, case in enumerate(jobs, start=1):
        if canceled:
            break
        run = {
            "id": uuid.uuid4().hex[:12],
            "caseId": case["id"],
            "caseName": case["name"],
            "env": env["name"],
            "envId": env["id"],
            "batchId": batch_id,
            "scenario": scenario_name,
            "status": "running",
            "duration": 0,
            "startedAt": _now(),
            "logs": [],
            "proc": None,
            "canceled": False,
            "seq": index,
        }
        with _lock:
            _runs[run["id"]] = run
        db.save_run(run)
        _append(run, "i", f"开始执行：{case['name']}")
        _append(run, "i", f"环境：{env['name']} ({env.get('baseUrl')})")
        _append(run, "i", f"变量：{_vars_text(env)}")
        _append(run, "i", "登录态：已注入" if state_path else "登录态：未配置（用例需自行登录）")
        if visual:
            _append(run, "i", f"可视化执行：有头浏览器 + 慢放 {slowmo}ms")
        if state_path and env.get("clearKeys"):
            _append(run, "i", "已忽略 localStorage 键：" + ", ".join(env["clearKeys"]))
        try:
            _exec_one(run, case, env, state_path, visual, slowmo, vars_path)
        except Exception as e:
            run["status"] = "failed"
            _append(run, "err", f"执行器异常：{e}")
        finally:
            run["proc"] = None
            _sync_runvars(env, vars_path, run)
        if run["status"] == "canceled":
            canceled = run.get("cancel_all", False)
        if canceled:
            break
    if state_path:
        try:
            os.remove(state_path)
        except OSError:
            pass
    db.mark_interrupted()


VARS_FIXTURE = '''


@pytest.fixture(scope="session")
def vars():
    """跨用例记录/复用数据：vars.set("site_name", 值) 后续用例用 vars.get 或 {{site_name}}"""

    class _Vars:
        path = os.environ.get("UIA_VARS_FILE")

        def _load(self):
            try:
                with open(self.path, encoding="utf-8") as f:
                    return json.load(f)
            except Exception:
                return {}

        def get(self, key, default=None):
            return self._load().get(key, default)

        def set(self, key, value):
            data = self._load()
            data[str(key)] = "" if value is None else str(value)
            with open(self.path, "w", encoding="utf-8") as f:
                json.dump(data, f, ensure_ascii=False)
            return value

    return _Vars()
'''

SHARED_CONFTEST = '''import json
import os

import pytest
from playwright.sync_api import sync_playwright


@pytest.fixture(scope="session")
def app_url():
    return os.environ["TEST_BASE_URL"].rstrip("/")


@pytest.fixture(scope="session")
def env_vars():
    return json.loads(os.environ.get("TEST_ENV_VARS", "{}"))


@pytest.fixture(scope="session")
def auth_state():
    return os.environ.get("TEST_AUTH_STATE")


@pytest.fixture(scope="session")
def _shared_context(auth_state):
    with sync_playwright() as p:
        headed = os.environ.get("UIA_HEADED") == "1"
        slow = int(os.environ.get("UIA_SLOWMO", "300")) if headed else 0
        browser = p.chromium.launch(headless=not headed, slow_mo=slow)
        args = {"viewport": {"width": 1440, "height": 900}}
        if auth_state and os.path.exists(auth_state):
            args["storage_state"] = auth_state
        ctx = browser.new_context(**args)
        yield ctx
        try:
            ctx.close()
        except Exception:
            pass
        browser.close()


@pytest.fixture(scope="session")
def page(_shared_context):
    pg = _shared_context.pages[0] if _shared_context.pages else _shared_context.new_page()
    yield pg
'''

GOTO_RE = re.compile(r"^\s*page\.goto\(app_url\)\s*$", re.MULTILINE)
RESULT_RE = re.compile(r"^(\S+\.py)::(\S+)\s+(PASSED|FAILED|ERROR|SKIPPED)")
TEST_ID_RE = re.compile(r"^(\S+\.py)::(\S+)")
RESULT_WORD_RE = re.compile(r"^(PASSED|FAILED|ERROR|SKIPPED)\b")
STEP_TOTAL_RE = re.compile(r"__UIA_STEPS__ (\d+)")
STEP_RE = re.compile(r"__UIA_STEP__ (\d+) (.*)")


def _parse_result_line(text, state):
    """pytest -s 会把用例自己的 print 粘到测试名后面，结果词可能单独一行。"""
    tid = TEST_ID_RE.match(text)
    if tid:
        state["test"] = (tid.group(1), tid.group(2))
        rest = text[tid.end():]
    else:
        rest = text
    if not rest.strip():
        return None
    word = RESULT_WORD_RE.match(rest.strip() if not tid else rest.lstrip())
    if not word:
        return None
    if not tid and not RESULT_WORD_RE.match(text.strip()):
        return None
    name = state.get("test")
    if not name:
        return None
    return name[0], name[1], word.group(1)


def _strip_goto(code):
    return GOTO_RE.sub("    # 共享会话：承接上一步页面，跳过初始 goto", code, count=1)


def _exec_shared(jobs, env, batch_id, scenario_name, state_path=None, visual=False, slowmo=300):
    workdir = tempfile.mkdtemp(prefix="uia-scenario-")
    vars_path = _vars_file(env)
    with open(os.path.join(workdir, "conftest.py"), "w", encoding="utf-8") as f:
        f.write(SHARED_CONFTEST + SCREENSHOT_FIXTURE + VARS_FIXTURE)

    runs = []
    shared_data = {}
    for i, case in enumerate(jobs):
        name = f"test_{i + 1:02d}.py"
        data_values = _resolve_data_vars(env)
        for _k, _v in data_values.items():
            shared_data.setdefault(_k, _v)
        original = _expand_placeholders(case["code"] or "", data_values)
        code = original if i == 0 else _strip_goto(original)
        stripped = code != original
        with open(os.path.join(workdir, name), "w", encoding="utf-8") as f:
            f.write(code)
        run = {
            "id": uuid.uuid4().hex[:12],
            "caseId": case["id"],
            "caseName": case["name"],
            "env": env["name"],
            "envId": env["id"],
            "batchId": batch_id,
            "scenario": scenario_name,
            "status": "pending",
            "duration": 0,
            "startedAt": _now(),
            "logs": [],
            "proc": None,
            "canceled": False,
            "file": name,
            "seq": i + 1,
        }
        with _lock:
            _runs[run["id"]] = run
        db.save_run(run)
        if stripped:
            _append(run, "i", "共享会话：跳过初始 goto，承接上一步页面")
        if data_values:
            _append(run, "i", "数据变量：" + ", ".join(f"{k}={v}" for k, v in data_values.items()))
        runs.append(run)

    runs[0]["status"] = "running"
    _append(runs[0], "i", f"共享会话：{len(runs)} 条用例共用一个浏览器上下文")
    _append(runs[0], "i", f"环境：{env['name']} ({env.get('baseUrl')})")
    _append(runs[0], "i", "登录态：已注入" if state_path else "登录态：未配置（用例需自行登录）")
    if visual:
        _append(runs[0], "i", f"可视化执行：有头浏览器 + 慢放 {slowmo}ms")
    if state_path and env.get("clearKeys"):
        _append(runs[0], "i", "已忽略 localStorage 键：" + ", ".join(env["clearKeys"]))

    shared_env_map = {v["key"]: v.get("value") for v in env.get("variables") or [] if v.get("key")}
    shared_env_map.update(shared_data)
    child_env = os.environ.copy()
    child_env["TEST_BASE_URL"] = env.get("baseUrl") or ""
    child_env["TEST_ENV_VARS"] = json.dumps(shared_env_map, ensure_ascii=False)
    child_env["PLAYWRIGHT_BROWSERS_PATH"] = BROWSERS_PATH
    child_env["PYTHONIOENCODING"] = "utf-8"
    child_env["UIA_SHOT_DIR"] = SHOT_DIR
    child_env["UIA_SHOT_IDS"] = json.dumps({run["file"][:-3]: _shot_base(run["caseName"], run["id"]) for run in runs})
    if visual:
        child_env["UIA_HEADED"] = "1"
        child_env["UIA_SLOWMO"] = str(slowmo)
    if state_path:
        child_env["TEST_AUTH_STATE"] = state_path
    if vars_path:
        child_env["UIA_VARS_FILE"] = vars_path

    proc = subprocess.Popen(
        [sys.executable, "-m", "pytest", "-v", "-s", "--tb=short", "-p", "no:cacheprovider"],
        cwd=workdir,
        env=child_env,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        encoding="utf-8",
        errors="replace",
        bufsize=1,
    )
    for run in runs:
        run["proc"] = proc
    started = time.monotonic()
    idx = 0
    buffer = []
    result_state = {}
    last_mark = started

    def finish(run, status, note=None):
        run["duration"] = round(time.monotonic() - last_mark, 1)
        run["status"] = status
        _finalize_steps(run, 0 if status == "passed" else 1)
        if note:
            _append(run, "ok" if status == "passed" else "err", note)
        _attach_screenshot(run)
        db.save_run(run)

    watchdog = threading.Timer(CASE_TIMEOUT * max(1, len(runs)) * (3 if visual else 1), lambda: _kill(runs[0]))
    watchdog.daemon = True
    watchdog.start()

    try:
        for line in proc.stdout:
            text = line.rstrip()
            tid = TEST_ID_RE.match(text)
            if tid:
                result_state["test"] = (tid.group(1), tid.group(2))
            total = STEP_TOTAL_RE.search(text)
            if total:
                cur = runs[min(idx, len(runs) - 1)]
                n = int(total.group(1))
                cur["steps"] = [{"seq": s, "label": "", "status": "pending"} for s in range(1, n + 1)]
                continue
            step = STEP_RE.search(text)
            if step:
                cur = runs[min(idx, len(runs) - 1)]
                _mark_step(cur, int(step.group(1)), step.group(2).strip())
                buffer.append(f"步骤 {step.group(1)}：{step.group(2).strip()}")
                continue
            parsed = _parse_result_line(text, result_state)
            if parsed:
                m = parsed
                if idx >= len(runs) or m[0] != runs[idx].get("file"):
                    # 汇总行（FAILED test_xx.py::… - …）不重复计数
                    continue
                if idx < len(runs):
                    run = runs[idx]
                    for ln in buffer:
                        if ln:
                            run["logs"].append({"level": "i", "msg": ln, "time": _now()})
                    status = m[2].lower()
                    status = {"passed": "passed", "failed": "failed", "error": "failed", "skipped": "canceled"}[status]
                    finish(run, status, f"{m[1]} → {m[2]}")
                    buffer = []
                    idx += 1
                    last_mark = time.monotonic()
                    if idx < len(runs):
                        runs[idx]["status"] = "running"
                        runs[idx]["startedAt"] = _now()
                        _append(runs[idx], "i", f"开始执行：{runs[idx]['caseName']}")
                        db.save_run(runs[idx])
                continue
            buffer.append(text)
    finally:
        watchdog.cancel()
        code = proc.wait()
        for run in runs:
            run["proc"] = None

    for run in runs[idx:]:
        if run["status"] in ("pending", "running"):
            was_running = run["status"] == "running"
            if any(r.get("canceled") for r in runs):
                finish(run, "canceled", "已取消（执行中被终止）" if was_running else "已取消，未执行")
                if not was_running:
                    run["duration"] = 0
                    db.save_run(run)
            else:
                finish(run, "failed", f"未执行（pytest 退出码 {code}），请查看上一条用例的日志")
                if not was_running:
                    run["duration"] = 0
                    db.save_run(run)

    shutil.rmtree(workdir, ignore_errors=True)
    _sync_runvars(env, vars_path, runs[-1] if runs else None)
    if state_path:
        try:
            os.remove(state_path)
        except OSError:
            pass
    db.mark_interrupted()


def start(cases, env, batch_id, scenario_name=None, shared=False, visual=False, slowmo=300):
    jobs = [c for c in cases]
    state_path = _write_state(env) if shared else None

    if shared:
        t = threading.Thread(target=_exec_shared, args=(jobs, env, batch_id, scenario_name, state_path, visual, slowmo), daemon=True)
    else:
        t = threading.Thread(target=_exec_sequence, args=(jobs, env, batch_id, scenario_name, visual, slowmo), daemon=True)
    t.start()
    _threads[batch_id] = t
    return batch_id


def cancel(run_id, cancel_all=False):
    run = _runs.get(run_id)
    if not run:
        return False
    run["canceled"] = True
    run["cancel_all"] = cancel_all
    _kill(run)
    return True
