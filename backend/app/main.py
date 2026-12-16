from datetime import datetime
import os
import re
import time
import traceback

from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse

from . import applog, cases_store, db, elementpick, lifecycle, loginstate, recording, report as report_svc, runner

app = FastAPI(title="UI 自动化平台")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
    allow_methods=["*"],
    allow_headers=["*"],
)


_HTTP_SKIP = ("/api/ping", "/api/bye", "/api/logs", "/api/screenshots")
_HTTP_POLL_RE = re.compile(r"^/api/(recording|element-pick|login-state)/[^/]+$")


def _should_log_http(request):
    path = request.url.path
    if not path.startswith("/api/"):
        return False
    if path.startswith(_HTTP_SKIP):
        return False
    if request.method == "GET" and _HTTP_POLL_RE.match(path):
        return False
    return True


@app.middleware("http")
async def _log_requests(request: Request, call_next):
    started = time.monotonic()
    try:
        response = await call_next(request)
    except Exception:
        applog.record(
            "error.unhandled",
            f"{request.method} {request.url.path} 未处理异常",
            level="error",
            category="error",
            detail={"path": request.url.path, "traceback": traceback.format_exc()[-4000:]},
            status=500,
            duration_ms=int((time.monotonic() - started) * 1000),
        )
        raise
    if _should_log_http(request):
        try:
            status = response.status_code
            applog.record(
                "http.request",
                f"{request.method} {request.url.path} → {status}",
                level="warn" if status >= 400 else "info",
                category="http",
                detail={
                    "method": request.method,
                    "path": request.url.path,
                    "query": dict(request.query_params),
                    "client": request.client.host if request.client else None,
                },
                status=status,
                duration_ms=int((time.monotonic() - started) * 1000),
            )
        except Exception:
            pass
    return response


@app.exception_handler(Exception)
async def _unhandled_exception(request: Request, exc: Exception):
    return JSONResponse(status_code=500, content={"detail": "服务器内部错误"})


def _now():
    return datetime.now().astimezone().isoformat(timespec="seconds")


@app.on_event("startup")
def startup():
    db.init()
    db.mark_interrupted()
    lifecycle.start()
    applog.record("system.start", f"后端启动（PID {os.getpid()}）", category="system")


@app.post("/api/ping")
def ping():
    return lifecycle.ping()


@app.post("/api/bye")
def bye():
    return lifecycle.bye()



def _env_names(env_ids):
    names = {e["id"]: e["name"] for e in db.list_envs()}
    return [names.get(i, f"#{i}") for i in (env_ids or [])]


def _find_case(case_id):
    return next((c for c in db.list_cases() if c["id"] == case_id), None)

@app.get("/api/cases")
def list_cases():
    return db.list_cases()


@app.post("/api/cases")
def create_case(payload: dict):
    cases = db.save_case({**payload, "updatedAt": _now()})
    case = cases[0]
    filename = cases_store.write_case(case, _env_names(case.get("envIds")))
    res = db.set_case_file(case["id"], filename)
    applog.record("case.create", f"新建用例「{case.get('name')}」", case_id=case["id"])
    return res


@app.put("/api/cases/{case_id}")
def update_case(case_id: int, payload: dict):
    current = _find_case(case_id)
    keep_file = payload.get("file")
    if keep_file is None and current:
        keep_file = current.get("file")
    cases = db.save_case({**payload, "updatedAt": _now(), "file": keep_file}, case_id)
    case = next((c for c in cases if c["id"] == case_id), None)
    if case and case.get("file"):
        old_file = case["file"]
        new_file = cases_store.write_case(case, _env_names(case.get("envIds")))
        if new_file != old_file:
            cases_store.delete_case_file(old_file)
            cases = db.set_case_file(case_id, new_file)
    applog.record("case.update", f"修改用例「{(case or {}).get('name') or case_id}」", case_id=case_id)
    return cases


@app.post("/api/cases/{case_id}/duplicate")
def duplicate_case(case_id: int):
    src = _find_case(case_id)
    cases = db.duplicate_case(case_id)
    copy = cases[0]
    if src and src.get("file"):
        new_file = cases_store.copy_case_file(src["file"], copy["id"], copy["name"])
        if new_file:
            cases = db.set_case_file(copy["id"], new_file)
    applog.record("case.duplicate", f"复制用例「{(src or {}).get('name') or case_id}」", case_id=copy["id"])
    return cases


@app.delete("/api/cases/{case_id}")
def delete_case(case_id: int):
    current = _find_case(case_id)
    if current:
        cases_store.delete_case_file(current.get("file"))
    res = db.delete_case(case_id)
    applog.record("case.delete", f"删除用例「{(current or {}).get('name') or case_id}」", case_id=case_id)
    return res


@app.post("/api/cases/batch-delete")
def delete_cases(payload: dict):
    ids = [int(i) for i in payload.get("ids") or []]
    if not ids:
        raise HTTPException(400, "未选择用例")
    for cid in ids:
        case = _find_case(cid)
        if case:
            cases_store.delete_case_file(case.get("file"))
    res = db.delete_cases(ids)
    applog.record("case.batch_delete", f"批量删除 {len(ids)} 条用例", detail={"ids": ids})
    return res


@app.post("/api/cases/unbind-env")
def unbind_env(payload: dict):
    ids = [int(i) for i in payload.get("ids") or []]
    env_id = payload.get("envId")
    if not ids or not env_id:
        raise HTTPException(400, "参数不完整")
    res = db.unbind_env(ids, int(env_id))
    applog.record("case.unbind_env", f"从环境 #{env_id} 移除 {len(ids)} 条用例", env_id=int(env_id), detail={"ids": ids})
    return res


@app.get("/api/envs")
def list_envs():
    return db.list_envs()


@app.post("/api/envs")
def create_env(payload: dict):
    res = db.save_env(payload)
    env = res[0] if isinstance(res, list) and res else None
    applog.record("env.create", f"新建环境「{(payload or {}).get('name')}」", env_id=(env or {}).get("id"), detail={"baseUrl": payload.get("baseUrl")})
    return res


@app.put("/api/envs/{env_id}")
def update_env(env_id: int, payload: dict):
    res = db.save_env(payload, env_id)
    applog.record("env.update", f"修改环境「{(payload or {}).get('name') or env_id}」", env_id=env_id)
    return res


@app.post("/api/envs/{env_id}/duplicate")
def duplicate_env(env_id: int):
    res = db.duplicate_env(env_id)
    applog.record("env.duplicate", f"复制环境 #{env_id}", env_id=env_id)
    return res


@app.delete("/api/envs/{env_id}")
def delete_env(env_id: int):
    res = db.delete_env(env_id)
    applog.record("env.delete", f"删除环境 #{env_id}", env_id=env_id)
    return res


@app.get("/api/scenarios")
def list_scenarios():
    return db.list_scenarios()


@app.post("/api/scenarios")
def create_scenario(payload: dict):
    res = db.save_scenario({**payload, "updatedAt": _now()})
    sc = res[0] if isinstance(res, list) and res else None
    applog.record("scenario.create", f"新建场景「{(payload or {}).get('name')}」", detail={"id": (sc or {}).get("id"), "caseIds": payload.get("caseIds"), "shared": payload.get("sharedSession")})
    return res


@app.put("/api/scenarios/{scenario_id}")
def update_scenario(scenario_id: int, payload: dict):
    res = db.save_scenario({**payload, "updatedAt": _now()}, scenario_id)
    applog.record("scenario.update", f"修改场景「{(payload or {}).get('name') or scenario_id}」", detail={"id": scenario_id, "caseIds": payload.get("caseIds"), "shared": payload.get("sharedSession")})
    return res


@app.delete("/api/scenarios/{scenario_id}")
def delete_scenario(scenario_id: int):
    res = db.delete_scenario(scenario_id)
    applog.record("scenario.delete", f"删除场景 #{scenario_id}")
    return res


@app.get("/api/modules")
def list_modules():
    return db.list_modules()


@app.post("/api/modules")
def create_module(payload: dict):
    name = (payload.get("name") or "").strip()
    if not name:
        raise HTTPException(400, "模块名不能为空")
    if any(m["name"] == name for m in db.list_modules()):
        raise HTTPException(400, "模块已存在")
    return db.ensure_module(name)


@app.post("/api/modules/ensure")
def ensure_module(payload: dict):
    return db.ensure_module((payload.get("name") or "").strip())


@app.put("/api/modules/{module_id}")
def rename_module(module_id: int, payload: dict):
    name = (payload.get("name") or "").strip()
    if not name:
        raise HTTPException(400, "模块名不能为空")
    try:
        return db.rename_module(module_id, name)
    except ValueError as e:
        raise HTTPException(400, str(e))


@app.delete("/api/modules/{module_id}")
def delete_module(module_id: int):
    try:
        return db.delete_module(module_id)
    except ValueError as e:
        raise HTTPException(400, str(e))


@app.get("/api/runs")
def list_runs():
    return db.list_runs()


@app.get("/api/runs/{run_id}")
def get_run(run_id: str):
    run = db.get_run(run_id)
    if not run:
        raise HTTPException(404, "run not found")
    return run


@app.post("/api/runs/batch-delete")
def delete_runs(payload: dict):
    ids = [str(i) for i in payload.get("ids") or []]
    if not ids:
        raise HTTPException(400, "未选择记录")
    shots = []
    for rid in ids:
        run = db.get_run(rid)
        if run and run.get("screenshot"):
            shots.append(run["screenshot"])
    try:
        deleted = db.delete_runs(ids)
    except ValueError as e:
        raise HTTPException(400, str(e))
    for name in shots:
        try:
            os.remove(os.path.join(runner.SHOT_DIR, name))
        except OSError:
            pass
    applog.record("run.delete", f"删除执行记录 {len(ids)} 条", detail={"ids": ids[:50]})
    return {"deleted": deleted}


@app.get("/api/reports/{batch_id}")
def get_report(batch_id: int):
    data = report_svc.build_report(batch_id)
    if not data:
        raise HTTPException(404, "该批次没有执行记录")
    return data


@app.get("/api/screenshots/{name}")
def get_screenshot(name: str):
    if "/" in name or "\\" in name or ".." in name or not name.lower().endswith(".png"):
        raise HTTPException(400, "非法文件名")
    path = os.path.join(runner.SHOT_DIR, name)
    if not os.path.exists(path):
        raise HTTPException(404, "截图不存在")
    return FileResponse(path, media_type="image/png")


@app.post("/api/runs")
def start_run(payload: dict):
    env = db.get_env(payload.get("envId"))
    if not env:
        raise HTTPException(400, "环境不存在")
    if not env["enabled"]:
        raise HTTPException(400, "环境已停用")

    cases = db.list_cases()
    shared = False
    if payload.get("scenarioId"):
        scenario = next((s for s in db.list_scenarios() if s["id"] == payload["scenarioId"]), None)
        if not scenario:
            raise HTTPException(400, "场景不存在")
        ids = scenario["caseIds"]
        name = scenario["name"]
        shared = bool(scenario.get("sharedSession"))
    else:
        ids = payload.get("caseIds") or []
        name = None

    by_id = {c["id"]: c for c in cases}
    jobs = []
    skipped = 0
    for case_id in ids:
        case = by_id.get(case_id)
        env_ids = case.get("envIds") if case else None
        if not case or (env_ids is not None and env["id"] not in env_ids):
            skipped += 1
            continue
        jobs.append(case)

    if not jobs:
        raise HTTPException(400, "没有适用于当前环境的用例")

    batch_id = int(datetime.now().timestamp() * 1000)
    visual = bool(payload.get("visual"))
    try:
        slowmo = int(payload.get("slowmo") or 300)
    except (TypeError, ValueError):
        slowmo = 300
    runner.start(jobs, env, batch_id, name, shared=shared, visual=visual, slowmo=slowmo)
    applog.record(
        "run.start",
        f"提交执行：{name or '临时用例'} → {env['name']}（{len(jobs)} 条，共享会话={'是' if shared else '否'}）",
        env_id=env["id"],
        detail={"batchId": batch_id, "caseIds": [j["id"] for j in jobs], "scenario": name, "shared": shared, "visual": visual, "slowmo": slowmo, "skipped": skipped},
    )
    return {"batchId": batch_id, "count": len(jobs), "skipped": skipped, "visual": visual, "slowmo": slowmo}


@app.post("/api/runs/{run_id}/cancel")
def cancel_run(run_id: str):
    if not runner.cancel(run_id, cancel_all=True):
        raise HTTPException(404, "运行中的任务不存在")
    applog.record("run.cancel", f"取消执行 {run_id}", run_id=run_id)
    return {"ok": True}


@app.post("/api/generate")
def generate_script(payload: dict):
    env_id = payload.get("envId")
    env = db.get_env(int(env_id)) if env_id else None
    if env_id and not env:
        raise HTTPException(400, "环境不存在")
    code = recording.generate(
        payload.get("rawActions") or [],
        env or {"variables": [], "baseUrl": ""},
        payload.get("name") or "preview",
        payload.get("sid") or "preview",
    )
    return {"code": code}


@app.post("/api/recording/start")
def recording_start(payload: dict):
    env = next((e for e in db.list_envs() if e["id"] == payload.get("envId")), None)
    if not env:
        raise HTTPException(400, "环境不存在")
    sid = recording.start(env, payload.get("name"))
    applog.record("recording.start", f"开始录制：{env['name']}", env_id=env["id"], detail={"sid": sid, "name": payload.get("name")})
    return {"sid": sid}


@app.get("/api/recording/{sid}")
def recording_get(sid: str):
    return recording.get(sid)


@app.post("/api/recording/{sid}/stop")
def recording_stop(sid: str):
    res = recording.stop(sid)
    if not res:
        raise HTTPException(404, "录制会话不存在")
    applog.record(
        "recording.stop",
        f"结束录制：{res.get('count', 0)} 步" + ("（有错误）" if res.get("error") else ""),
        level="warn" if res.get("error") else "info",
        detail={"sid": sid, "count": res.get("count"), "error": res.get("error")},
    )
    return res


@app.post("/api/envs/{env_id}/pick-element")
def pick_element(env_id: int):
    env = db.get_env(env_id)
    if not env:
        raise HTTPException(404, "环境不存在")
    sid = elementpick.start(env)
    applog.record("pick.start", f"捕获元素：{env['name']}", env_id=env_id, detail={"sid": sid})
    return {"sid": sid}


@app.get("/api/element-pick/{sid}")
def pick_element_status(sid: str):
    return elementpick.get(sid)


@app.post("/api/element-pick/{sid}/cancel")
def pick_element_cancel(sid: str):
    res = elementpick.cancel(sid)
    applog.record("pick.cancel", f"取消元素捕获 {sid}", detail={"sid": sid})
    return res


@app.post("/api/envs/{env_id}/login-state")
def capture_login_state(env_id: int):
    env = db.get_env(env_id)
    if not env:
        raise HTTPException(404, "环境不存在")
    sid = loginstate.start(env)
    applog.record("login.start", f"打开登录窗口：{env['name']}", env_id=env_id, detail={"sid": sid})
    return {"sid": sid}


@app.get("/api/login-state/{sid}")
def login_state_status(sid: str):
    return loginstate.get(sid)


@app.post("/api/login-state/{sid}/save")
def login_state_save(sid: str):
    res = loginstate.save(sid)
    if not res:
        raise HTTPException(404, "会话不存在")
    applog.record("login.save", f"保存登录态 {sid}", detail={"sid": sid})
    return res


@app.delete("/api/envs/{env_id}/login-state")
def clear_login_state(env_id: int):
    db.clear_env_state(env_id)
    applog.record("login.clear", f"清除环境 #{env_id} 的登录态", env_id=env_id)
    return {"ok": True}


@app.delete("/api/login-state/{sid}")
def abort_login_state(sid: str):
    res = loginstate.abort(sid)
    if not res:
        raise HTTPException(404, "会话不存在")
    applog.record("login.abort", f"放弃登录态捕获 {sid}", detail={"sid": sid})
    return res


@app.get("/api/logs")
def list_app_logs(
    level: str = None,
    category: str = None,
    action: str = None,
    q: str = None,
    ts_from: str = Query(None, alias="from"),
    ts_to: str = Query(None, alias="to"),
    page: int = 1,
    page_size: int = 50,
):
    return db.query_app_logs(
        level=level or None, category=category or None, action=action or None, q=q or None,
        ts_from=ts_from or None, ts_to=ts_to or None, page=page, page_size=page_size,
    )


@app.delete("/api/logs")
def clear_app_logs(before: str = None):
    db.clear_app_logs(before)
    applog.record("logs.clear", "清空平台运行日志" + (f"（早于 {before}）" if before else ""), category="system")
    return {"ok": True}


# 打包后的前端（frontend/dist）存在时，由后端直接提供页面：单服务模式，浏览器只访问 8000
_DIST = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "frontend", "dist")
if os.path.isdir(_DIST):
    from fastapi.staticfiles import StaticFiles

    app.mount("/", StaticFiles(directory=_DIST, html=True), name="ui")
