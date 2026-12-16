import json
import os
import sqlite3
import threading
from datetime import datetime, timedelta

DB_PATH = os.path.join(os.path.dirname(os.path.dirname(__file__)), "app.db")
_lock = threading.RLock()

SCHEMA = """
CREATE TABLE IF NOT EXISTS cases (
  id INTEGER PRIMARY KEY, name TEXT, module TEXT, tags TEXT, envIds TEXT, code TEXT, updatedAt TEXT, file TEXT,
  rawActions TEXT
);
CREATE TABLE IF NOT EXISTS envs (
  id INTEGER PRIMARY KEY, name TEXT, baseUrl TEXT, enabled INTEGER, variables TEXT, clearKeys TEXT,
  dataVars TEXT, bindings TEXT
);
CREATE TABLE IF NOT EXISTS scenarios (
  id INTEGER PRIMARY KEY, name TEXT, module TEXT, caseIds TEXT, updatedAt TEXT
);
CREATE TABLE IF NOT EXISTS runs (
  id TEXT PRIMARY KEY, caseId INTEGER, caseName TEXT, env TEXT, envId INTEGER, batchId INTEGER,
  scenario TEXT, status TEXT, duration REAL, startedAt TEXT, logs TEXT, exitCode INTEGER, screenshot TEXT, seq INTEGER,
  steps TEXT
);
CREATE TABLE IF NOT EXISTS modules (
  id INTEGER PRIMARY KEY, name TEXT UNIQUE
);
CREATE TABLE IF NOT EXISTS runvars (
  envId INTEGER, key TEXT, value TEXT, updatedAt TEXT, PRIMARY KEY (envId, key)
);
CREATE TABLE IF NOT EXISTS app_logs (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  ts TEXT NOT NULL, level TEXT, category TEXT, action TEXT, message TEXT, detail TEXT,
  status INTEGER, durationMs INTEGER, envId INTEGER, caseId INTEGER, runId TEXT
);
CREATE INDEX IF NOT EXISTS idx_app_logs_ts ON app_logs(ts);
CREATE INDEX IF NOT EXISTS idx_app_logs_level ON app_logs(level);
CREATE INDEX IF NOT EXISTS idx_app_logs_category ON app_logs(category);
CREATE INDEX IF NOT EXISTS idx_app_logs_action ON app_logs(action);
"""

SAMPLE_CODE = '''from playwright.sync_api import expect


def test_todo_add(page, app_url):
    page.goto(app_url)
    page.get_by_placeholder("What needs to be done?").fill("买牛奶")
    page.keyboard.press("Enter")
    expect(page.locator(".todo-list li")).to_have_count(1)
'''

SAMPLE_CODE_2 = '''from playwright.sync_api import expect


def test_todo_complete(page, app_url):
    page.goto(app_url)
    box = page.get_by_placeholder("What needs to be done?")
    box.fill("写周报")
    box.press("Enter")
    page.locator(".todo-list li").first.get_by_role("checkbox").check()
    expect(page.locator(".todo-list li.completed")).to_have_count(1)
'''


def conn():
    c = sqlite3.connect(DB_PATH, check_same_thread=False)
    c.row_factory = sqlite3.Row
    return c


def query(sql, args=()):
    with _lock, conn() as c:
        return [dict(r) for r in c.execute(sql, args).fetchall()]


def execute(sql, args=()):
    with _lock, conn() as c:
        c.execute(sql, args)
        c.commit()


def _json(v):
    return json.dumps(v, ensure_ascii=False)


def _loads(v, default):
    try:
        return json.loads(v) if v else default
    except ValueError:
        return default


def init():
    with _lock, conn() as c:
        c.executescript(SCHEMA)
        cols = {r[1] for r in c.execute("PRAGMA table_info(envs)").fetchall()}
        if "storageState" not in cols:
            c.execute("ALTER TABLE envs ADD COLUMN storageState TEXT")
        if "storageAt" not in cols:
            c.execute("ALTER TABLE envs ADD COLUMN storageAt TEXT")
        if "clearKeys" not in cols:
            c.execute("ALTER TABLE envs ADD COLUMN clearKeys TEXT")
        if "dataVars" not in cols:
            c.execute("ALTER TABLE envs ADD COLUMN dataVars TEXT")
        if "bindings" not in cols:
            c.execute("ALTER TABLE envs ADD COLUMN bindings TEXT")
        scols = {r[1] for r in c.execute("PRAGMA table_info(scenarios)").fetchall()}
        if "sharedSession" not in scols:
            c.execute("ALTER TABLE scenarios ADD COLUMN sharedSession INTEGER DEFAULT 0")
        ccols = {r[1] for r in c.execute("PRAGMA table_info(cases)").fetchall()}
        if "file" not in ccols:
            c.execute("ALTER TABLE cases ADD COLUMN file TEXT")
        if "rawActions" not in ccols:
            c.execute("ALTER TABLE cases ADD COLUMN rawActions TEXT")
        rcols = {r[1] for r in c.execute("PRAGMA table_info(runs)").fetchall()}
        if "screenshot" not in rcols:
            c.execute("ALTER TABLE runs ADD COLUMN screenshot TEXT")
        if "seq" not in rcols:
            c.execute("ALTER TABLE runs ADD COLUMN seq INTEGER")
        if "steps" not in rcols:
            c.execute("ALTER TABLE runs ADD COLUMN steps TEXT")
        c.execute("UPDATE cases SET envIds=NULL WHERE envIds='[]'")
        c.commit()
        now = "2026-11-10T09:12:00+08:00"
        if c.execute("SELECT count(*) FROM cases").fetchone()[0] == 0:
            c.executemany(
                "INSERT INTO cases(id,name,module,tags,envIds,code,updatedAt) VALUES(?,?,?,?,?,?,?)",
                [
                    (1, "购物车-新增待办", "待办", _json(["smoke"]), _json(None), SAMPLE_CODE, now),
                    (2, "购物车-勾选完成", "待办", _json(["核心"]), _json(None), SAMPLE_CODE_2, now),
                    (3, "购物车-失败示例", "待办", _json([]), _json([1]), SAMPLE_CODE.replace("to_have_count(1)", "to_have_count(2)"), now),
                ],
            )
        if c.execute("SELECT count(*) FROM envs").fetchone()[0] == 0:
            c.executemany(
                "INSERT INTO envs(id,name,baseUrl,enabled,variables) VALUES(?,?,?,?,?)",
                [
                    (1, "甲方A-测试", "https://demo.playwright.dev/todomvc", 1, _json([{"key": "brand", "value": "A", "secret": False}])),
                    (2, "通用-演示", "https://demo.playwright.dev/todomvc", 1, _json([])),
                ],
            )
        if c.execute("SELECT count(*) FROM scenarios").fetchone()[0] == 0:
            c.execute(
                "INSERT INTO scenarios(id,name,module,caseIds,updatedAt) VALUES(?,?,?,?,?)",
                (1, "待办主流程", "待办", _json([1, 2]), now),
            )
        if c.execute("SELECT count(*) FROM modules").fetchone()[0] == 0:
            names = {r[0] for r in c.execute("SELECT module FROM cases WHERE module IS NOT NULL AND module != ''")}
            names |= {r[0] for r in c.execute("SELECT module FROM scenarios WHERE module IS NOT NULL AND module != ''")}
            c.executemany("INSERT OR IGNORE INTO modules(name) VALUES(?)", [(n,) for n in sorted(names)])
        c.commit()


# ---- cases ----

def list_cases():
    rows = query("SELECT * FROM cases ORDER BY id DESC")
    for r in rows:
        r["tags"] = _loads(r["tags"], [])
        r["envIds"] = _loads(r["envIds"], None)
        r["rawActions"] = _loads(r.get("rawActions"), None)
    return rows


def save_case(data, case_id=None):
    payload = (
        data.get("name"), data.get("module"), _json(data.get("tags", [])),
        _json(data.get("envIds")), data.get("code"), data.get("updatedAt"), data.get("file"),
    )
    has_raw = "rawActions" in data
    raw_json = _json(data.get("rawActions")) if has_raw else None
    if case_id:
        if has_raw:
            execute(
                "UPDATE cases SET name=?,module=?,tags=?,envIds=?,code=?,updatedAt=?,file=?,rawActions=? WHERE id=?",
                (*payload, raw_json, case_id),
            )
        else:
            execute("UPDATE cases SET name=?,module=?,tags=?,envIds=?,code=?,updatedAt=?,file=? WHERE id=?", (*payload, case_id))
    else:
        execute(
            "INSERT INTO cases(name,module,tags,envIds,code,updatedAt,file,rawActions) VALUES(?,?,?,?,?,?,?,?)",
            (*payload, raw_json),
        )
    return list_cases()


def set_case_file(case_id, filename):
    execute("UPDATE cases SET file=? WHERE id=?", (filename, case_id))
    return list_cases()


def duplicate_case(case_id):
    src = [c for c in list_cases() if c["id"] == case_id][0]
    execute(
        "INSERT INTO cases(name,module,tags,envIds,code,updatedAt,rawActions) VALUES(?,?,?,?,?,?,?)",
        (
            f"{src['name']}（副本）", src["module"], _json(src["tags"]), _json(src["envIds"]),
            src["code"], src["updatedAt"], _json(src.get("rawActions")),
        ),
    )
    return list_cases()


def unbind_env(case_ids, env_id):
    all_env_ids = [e["id"] for e in list_envs()]
    for c in list_cases():
        if c["id"] not in case_ids:
            continue
        current = all_env_ids if c["envIds"] is None else c["envIds"]
        kept = [i for i in current if i != env_id]
        execute("UPDATE cases SET envIds=? WHERE id=?", (_json(kept), c["id"]))
    return list_cases()


def delete_case(case_id):
    execute("DELETE FROM cases WHERE id=?", (case_id,))
    for s in list_scenarios():
        if case_id in s["caseIds"]:
            execute("UPDATE scenarios SET caseIds=? WHERE id=?", (_json([c for c in s["caseIds"] if c != case_id]), s["id"]))
    return list_cases()


def delete_cases(case_ids):
    if not case_ids:
        return list_cases()
    marks = ",".join("?" * len(case_ids))
    execute(f"DELETE FROM cases WHERE id IN ({marks})", tuple(case_ids))
    for s in list_scenarios():
        kept = [c for c in s["caseIds"] if c not in case_ids]
        if kept != s["caseIds"]:
            execute("UPDATE scenarios SET caseIds=? WHERE id=?", (_json(kept), s["id"]))
    return list_cases()


# ---- envs ----

def get_runvars(env_id):
    rows = query("SELECT key, value FROM runvars WHERE envId=?", (env_id,))
    return {r["key"]: r["value"] for r in rows}


def merge_runvars(env_id, mapping):
    rows = [(int(env_id), str(k), "" if v is None else str(v)) for k, v in (mapping or {}).items() if k]
    if not rows:
        return
    with _lock, conn() as c:
        c.executemany(
            "INSERT INTO runvars(envId, key, value) VALUES(?,?,?) "
            "ON CONFLICT(envId, key) DO UPDATE SET value=excluded.value",
            rows,
        )
        c.commit()


def clear_runvars(env_id):
    execute("DELETE FROM runvars WHERE envId=?", (env_id,))


def list_envs():
    rows = query("SELECT * FROM envs ORDER BY id")
    for r in rows:
        r["enabled"] = bool(r["enabled"])
        r["variables"] = _loads(r["variables"], [])
        r["clearKeys"] = _loads(r.get("clearKeys"), [])
        r["dataVars"] = _loads(r.get("dataVars"), [])
        r["bindings"] = _loads(r.get("bindings"), [])
        r["hasState"] = bool(r.pop("storageState", None))
    return rows


def get_env(env_id):
    rows = query("SELECT * FROM envs WHERE id=?", (env_id,))
    if not rows:
        return None
    r = rows[0]
    r["enabled"] = bool(r["enabled"])
    r["variables"] = _loads(r["variables"], [])
    r["clearKeys"] = _loads(r.get("clearKeys"), [])
    r["dataVars"] = _loads(r.get("dataVars"), [])
    r["bindings"] = _loads(r.get("bindings"), [])
    r["storageState"] = _loads(r.pop("storageState", None), None)
    return r


def set_env_state(env_id, state):
    from datetime import datetime

    execute(
        "UPDATE envs SET storageState=?, storageAt=? WHERE id=?",
        (json.dumps(state, ensure_ascii=False), datetime.now().astimezone().isoformat(timespec="seconds"), env_id),
    )


def clear_env_state(env_id):
    execute("UPDATE envs SET storageState=NULL, storageAt=NULL WHERE id=?", (env_id,))


def save_env(data, env_id=None):
    payload = (
        data.get("name"),
        data.get("baseUrl"),
        1 if data.get("enabled", True) else 0,
        _json(data.get("variables", [])),
        _json(data.get("clearKeys", [])),
        _json(data.get("dataVars", [])),
        _json(data.get("bindings", [])),
    )
    if env_id:
        execute(
            "UPDATE envs SET name=?,baseUrl=?,enabled=?,variables=?,clearKeys=?,dataVars=?,bindings=? WHERE id=?",
            (*payload, env_id),
        )
    else:
        execute(
            "INSERT INTO envs(name,baseUrl,enabled,variables,clearKeys,dataVars,bindings) VALUES(?,?,?,?,?,?,?)",
            payload,
        )
    return list_envs()


def _reset_var_cursor(vars_):
    out = []
    for v in vars_ or []:
        v = dict(v)
        v["current"] = v.get("start", 1)
        out.append(v)
    return out


def duplicate_env(env_id):
    src = [e for e in list_envs() if e["id"] == env_id][0]
    execute(
        "INSERT INTO envs(name,baseUrl,enabled,variables,clearKeys,dataVars,bindings) VALUES(?,?,?,?,?,?,?)",
        (
            f"{src['name']}（副本）",
            src["baseUrl"],
            1 if src["enabled"] else 0,
            _json(src["variables"]),
            _json(src["clearKeys"]),
            _json(_reset_var_cursor(src.get("dataVars"))),
            _json(src.get("bindings")),
        ),
    )
    return list_envs()


def next_var_value(env_id, key):
    """按环境的数据变量规则取值，并把游标推进一格（加锁，避免并发重号）。"""
    import uuid as _uuid

    with _lock:
        rows = query("SELECT dataVars FROM envs WHERE id=?", (env_id,))
        if not rows:
            return None
        vars_ = _loads(rows[0]["dataVars"], [])
        target = next((v for v in vars_ if v.get("key") == key), None)
        if not target:
            return None
        mode = target.get("mode", "seq")
        prefix = target.get("prefix", "") or ""
        cur = int(target.get("current", target.get("start", 1)) or 1)
        if mode == "list":
            values = target.get("values") or []
            if not values:
                return None
            value = str(values[cur % len(values)])
            target["current"] = cur + 1
        elif mode == "rand":
            value = prefix + _uuid.uuid4().hex[:6]
        else:
            width = int(target.get("width", 0) or 0)
            num = str(cur).zfill(width) if width else str(cur)
            value = f"{prefix}{num}"
            target["current"] = cur + int(target.get("step", 1) or 1)
        execute("UPDATE envs SET dataVars=? WHERE id=?", (_json(vars_), env_id))
        return value


def delete_env(env_id):
    execute("DELETE FROM envs WHERE id=?", (env_id,))
    return list_envs()


# ---- scenarios ----

def list_scenarios():
    rows = query("SELECT * FROM scenarios ORDER BY id DESC")
    for r in rows:
        r["caseIds"] = _loads(r["caseIds"], [])
        r["sharedSession"] = bool(r.get("sharedSession"))
    return rows


def save_scenario(data, scenario_id=None):
    payload = (
        data.get("name"),
        data.get("module"),
        _json(data.get("caseIds", [])),
        data.get("updatedAt"),
        1 if data.get("sharedSession") else 0,
    )
    if scenario_id:
        execute("UPDATE scenarios SET name=?,module=?,caseIds=?,updatedAt=?,sharedSession=? WHERE id=?", (*payload, scenario_id))
    else:
        execute("INSERT INTO scenarios(name,module,caseIds,updatedAt,sharedSession) VALUES(?,?,?,?,?)", payload)
    return list_scenarios()


def delete_scenario(scenario_id):
    execute("DELETE FROM scenarios WHERE id=?", (scenario_id,))
    return list_scenarios()


# ---- modules ----

def list_modules():
    rows = query("SELECT * FROM modules ORDER BY id")
    used = {r["module"] for r in query("SELECT module FROM cases WHERE module IS NOT NULL AND module != ''")}
    used |= {r["module"] for r in query("SELECT module FROM scenarios WHERE module IS NOT NULL AND module != ''")}
    for r in rows:
        r["cases"] = query("SELECT count(*) AS n FROM cases WHERE module=?", (r["name"],))[0]["n"]
        r["scenarios"] = query("SELECT count(*) AS n FROM scenarios WHERE module=?", (r["name"],))[0]["n"]
    # 兼容历史数据：用例/场景里出现过但模块表没有的名称
    known = {r["name"] for r in rows}
    for name in sorted(used - known):
        execute("INSERT OR IGNORE INTO modules(name) VALUES(?)", (name,))
    if used - known:
        return list_modules()
    return rows


def ensure_module(name):
    if name:
        execute("INSERT OR IGNORE INTO modules(name) VALUES(?)", (name,))
    return list_modules()


def rename_module(module_id, new_name):
    rows = query("SELECT * FROM modules WHERE id=?", (module_id,))
    if not rows:
        raise ValueError("模块不存在")
    old = rows[0]["name"]
    if old == new_name:
        return list_modules()
    if query("SELECT id FROM modules WHERE name=?", (new_name,)):
        raise ValueError("模块名已存在")
    execute("UPDATE cases SET module=? WHERE module=?", (new_name, old))
    execute("UPDATE scenarios SET module=? WHERE module=?", (new_name, old))
    execute("UPDATE modules SET name=? WHERE id=?", (new_name, module_id))
    return list_modules()


def delete_module(module_id):
    rows = query("SELECT * FROM modules WHERE id=?", (module_id,))
    if not rows:
        raise ValueError("模块不存在")
    name = rows[0]["name"]
    n_case = query("SELECT count(*) AS n FROM cases WHERE module=?", (name,))[0]["n"]
    n_sc = query("SELECT count(*) AS n FROM scenarios WHERE module=?", (name,))[0]["n"]
    if n_case or n_sc:
        raise ValueError(f"该模块下还有 {n_case} 条用例、{n_sc} 个场景，请先改到其他模块或删除")
    execute("DELETE FROM modules WHERE id=?", (module_id,))
    return list_modules()


# ---- runs ----

def list_runs(limit=100):
    rows = query("SELECT * FROM runs ORDER BY rowid DESC LIMIT ?", (limit,))
    for r in rows:
        r.pop("logs", None)
        r.pop("steps", None)
    return rows


def get_run(run_id):
    rows = query("SELECT * FROM runs WHERE id=?", (run_id,))
    if not rows:
        return None
    r = rows[0]
    r["logs"] = _loads(r["logs"], [])
    r["steps"] = _loads(r.get("steps"), None)
    return r


def save_run(run):
    payload = (
        run["caseId"], run["caseName"], run["env"], run.get("envId"), run.get("batchId"), run.get("scenario"),
        run["status"], run.get("duration", 0), run["startedAt"], _json(run.get("logs", [])), run.get("exitCode"),
        run.get("screenshot"), run.get("seq"), _json(run.get("steps")),
    )
    execute(
        "INSERT OR REPLACE INTO runs(id,caseId,caseName,env,envId,batchId,scenario,status,duration,startedAt,logs,exitCode,screenshot,seq,steps)"
        " VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
        (run["id"], *payload),
    )


def mark_interrupted():
    execute("UPDATE runs SET status='failed', exitCode=-1 WHERE status='running'")


def delete_runs(run_ids):
    if not run_ids:
        return 0
    with _lock, conn() as c:
        running = c.execute(
            f"SELECT count(*) FROM runs WHERE id IN ({','.join('?' * len(run_ids))}) AND status='running'",
            tuple(run_ids),
        ).fetchone()[0]
        if running:
            raise ValueError("包含运行中的记录，请先取消")
        c.execute(f"DELETE FROM runs WHERE id IN ({','.join('?' * len(run_ids))})", tuple(run_ids))
        c.commit()
    return len(run_ids)


# ---- app_logs（平台运行日志） ----


def insert_app_logs(entries):
    rows = [
        (
            e.get("ts"), e.get("level") or "info", e.get("category") or "action", e.get("action") or "",
            e.get("message") or "", _json(e.get("detail")), e.get("status"), e.get("durationMs"),
            e.get("envId"), e.get("caseId"), e.get("runId"),
        )
        for e in (entries or [])
    ]
    if not rows:
        return
    with _lock, conn() as c:
        c.executemany(
            "INSERT INTO app_logs(ts,level,category,action,message,detail,status,durationMs,envId,caseId,runId)"
            " VALUES(?,?,?,?,?,?,?,?,?,?,?)",
            rows,
        )
        c.commit()


def query_app_logs(level=None, category=None, action=None, q=None, ts_from=None, ts_to=None, page=1, page_size=50):
    where, args = [], []
    if level:
        where.append("level=?")
        args.append(level)
    if category:
        where.append("category=?")
        args.append(category)
    if action:
        where.append("action LIKE ?")
        args.append(action + "%")
    if ts_from:
        where.append("ts>=?")
        args.append(ts_from)
    if ts_to:
        where.append("ts<=?")
        args.append(ts_to)
    if q:
        where.append("(message LIKE ? OR action LIKE ? OR detail LIKE ?)")
        like = f"%{q}%"
        args += [like, like, like]
    clause = (" WHERE " + " AND ".join(where)) if where else ""
    try:
        page = max(1, int(page or 1))
    except (TypeError, ValueError):
        page = 1
    try:
        page_size = min(200, max(1, int(page_size or 50)))
    except (TypeError, ValueError):
        page_size = 50
    total = query(f"SELECT count(*) AS n FROM app_logs{clause}", tuple(args))[0]["n"]
    rows = query(
        f"SELECT * FROM app_logs{clause} ORDER BY id DESC LIMIT ? OFFSET ?",
        (*args, page_size, (page - 1) * page_size),
    )
    for r in rows:
        r["detail"] = _loads(r.get("detail"), None)
    return {"total": total, "page": page, "pageSize": page_size, "items": rows}


def clear_app_logs(before=None):
    if before:
        execute("DELETE FROM app_logs WHERE ts < ?", (before,))
        return
    execute("DELETE FROM app_logs")


def prune_app_logs(days=30, keep=50000):
    cutoff = (datetime.now().astimezone() - timedelta(days=days)).isoformat(timespec="seconds")
    execute("DELETE FROM app_logs WHERE ts < ?", (cutoff,))
    execute(
        "DELETE FROM app_logs WHERE id NOT IN (SELECT id FROM app_logs ORDER BY id DESC LIMIT ?)",
        (int(keep),),
    )
