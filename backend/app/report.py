import json
import sqlite3
from datetime import datetime

from . import db


def _error_lines(logs, limit=6):
    """从 pytest 输出里提取失败要点。"""
    picked = []
    for line in logs:
        msg = (line.get("msg") or "").strip()
        if not msg:
            continue
        if msg.startswith("E "):
            picked.append(msg[2:].strip())
        elif msg.startswith("test_case.py:") and " in " in msg:
            picked.append(msg)
        elif msg.startswith("FAILED test_case.py::"):
            picked.append(msg)
        if len(picked) >= limit:
            break
    return "\n".join(picked)


def _runs_of_batch(batch_id):
    rows = db.query("SELECT * FROM runs WHERE batchId=? ORDER BY COALESCE(seq, 0), rowid", (batch_id,))
    for r in rows:
        try:
            r["logs"] = json.loads(r["logs"]) if r["logs"] else []
        except ValueError:
            r["logs"] = []
        try:
            r["steps"] = json.loads(r["steps"]) if r.get("steps") else None
        except ValueError:
            r["steps"] = None
    return rows


def _seconds(started, duration):
    try:
        t = datetime.fromisoformat(started)
        return (t.timestamp() + float(duration or 0), t)
    except Exception:
        return (None, None)


def build_report(batch_id):
    runs = _runs_of_batch(batch_id)
    if not runs:
        return None

    counts = {"passed": 0, "failed": 0, "canceled": 0, "running": 0, "pending": 0}
    cases = []
    total_duration = 0.0
    first_ts = None
    last_ts = None

    for r in runs:
        status = r["status"] or "failed"
        counts[status] = counts.get(status, 0) + 1
        total_duration += float(r["duration"] or 0)
        end_ts, start_dt = _seconds(r["startedAt"], r["duration"])
        if start_dt:
            ts = start_dt.timestamp()
            first_ts = ts if first_ts is None else min(first_ts, ts)
        if end_ts:
            last_ts = end_ts if last_ts is None else max(last_ts, end_ts)

        cases.append(
            {
                "id": r["id"],
                "caseName": r["caseName"],
                "status": status,
                "duration": r["duration"] or 0,
                "startedAt": r["startedAt"],
                "screenshot": r.get("screenshot"),
                "error": _error_lines(r["logs"]) if status in ("failed", "canceled") else "",
                "steps": r.get("steps"),
            }
        )

    total = len(runs)
    finished = counts["running"] == 0 and counts["pending"] == 0
    return {
        "batchId": batch_id,
        "scenario": next((r["scenario"] for r in runs if r.get("scenario")), None),
        "env": runs[0]["env"],
        "complete": finished,
        "startedAt": runs[0]["startedAt"],
        "finishedAt": (
            datetime.fromtimestamp(last_ts).astimezone().isoformat(timespec="seconds") if last_ts else None
        ),
        "totalDuration": round(total_duration, 1),
        "total": total,
        "counts": counts,
        "passRate": round(counts["passed"] * 100 / total, 1) if total else 0,
        "cases": cases,
    }
