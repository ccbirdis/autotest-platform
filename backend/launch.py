"""无窗口启动器：由 pythonw 运行，负责拉起后端、等端口就绪、打开浏览器。"""
import os
import socket
import subprocess
import sys
import time
import webbrowser

BASE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(BASE)
LOG = os.path.join(BASE, "launcher.log")
PORT = 8000
URL = f"http://127.0.0.1:{PORT}"


def log(msg):
    with open(LOG, "a", encoding="utf-8") as f:
        f.write(f"[{time.strftime('%Y-%m-%d %H:%M:%S')}] {msg}\n")


def applog_write(action, message, level="info"):
    """启动器事件直接写进 app.db 的 app_logs（表还没建时静默忽略）。"""
    import sqlite3
    try:
        c = sqlite3.connect(os.path.join(BASE, "app.db"), timeout=5)
        c.execute(
            "INSERT INTO app_logs(ts,level,category,action,message) VALUES(?,?,?,?,?)",
            (time.strftime("%Y-%m-%dT%H:%M:%S%z")[:-2] + ":" + time.strftime("%z")[-2:], level, "system", action, message),
        )
        c.commit()
        c.close()
    except Exception:
        pass


def open_server_log():
    """server.log 超过 5MB 就轮转为 server.log.1。"""
    path = os.path.join(BASE, "server.log")
    try:
        if os.path.exists(path) and os.path.getsize(path) > 5 * 1024 * 1024:
            old = path + ".1"
            if os.path.exists(old):
                os.remove(old)
            os.replace(path, old)
    except OSError:
        pass
    return open(path, "a", encoding="utf-8", errors="replace")


def port_open(host="127.0.0.1", port=PORT, timeout=0.5):
    try:
        with socket.create_connection((host, port), timeout=timeout):
            return True
    except OSError:
        return False


def listener_pid(port=PORT):
    try:
        out = subprocess.run(["netstat", "-ano", "-p", "TCP"], capture_output=True, text=True, timeout=10).stdout
    except OSError:
        return None
    for line in out.splitlines():
        parts = line.split()
        if len(parts) >= 5 and parts[1].endswith(f":{port}") and parts[3].upper() == "LISTENING":
            try:
                return int(parts[4])
            except ValueError:
                return None
    return None


def cmdline_of(pid):
    try:
        out = subprocess.run(
            ["powershell", "-NoProfile", "-Command",
             f"(Get-CimInstance Win32_Process -Filter 'ProcessId={pid}').CommandLine"],
            capture_output=True, text=True, timeout=20,
        ).stdout.strip()
        return out
    except OSError:
        return ""


def stop_old_backend():
    """端口被本项目的旧后端占着就结束它，保证每次启动都是最新代码。"""
    pid = listener_pid()
    if not pid:
        return True
    cmd = cmdline_of(pid)
    if "uvicorn" not in cmd or "app.main:app" not in cmd:
        log(f"端口被其他程序占用（PID {pid}）：{cmd[:120]}，不处理")
        applog_write("system.launcher", f"端口 {PORT} 被其他程序占用（PID {pid}）", level="warn")
        return False
    log(f"发现旧后端进程 {pid}，结束并重启")
    subprocess.run(["taskkill", "/PID", str(pid), "/F"], capture_output=True)
    applog_write("system.restart", f"启动器：结束旧后端进程 {pid} 并重启")
    for _ in range(40):
        if not port_open():
            return True
        time.sleep(0.2)
    log("旧进程 8 秒内未退出")
    return False


def python_exe():
    exe = sys.executable or "python"
    if exe.lower().endswith("pythonw.exe"):
        candidate = exe[:-10] + "python.exe"
        if os.path.exists(candidate):
            return candidate
    return exe


def main():
    log("启动器开始")
    if not stop_old_backend():
        webbrowser.open(URL)
        log("已打开浏览器（沿用占用端口的服务）")
        return
    if port_open():
        log("端口仍被监听，跳过后端启动")
    else:
        child_env = os.environ.copy()
        child_env["UIA_EXIT_ON_NO_CLIENT"] = "1"
        out = open_server_log()
        flags = 0
        if os.name == "nt":
            flags = subprocess.CREATE_NO_WINDOW | subprocess.DETACHED_PROCESS
        subprocess.Popen(
            [python_exe(), "-m", "uvicorn", "app.main:app", "--host", "127.0.0.1", "--port", str(PORT)],
            cwd=BASE,
            env=child_env,
            stdout=out,
            stderr=subprocess.STDOUT,
            creationflags=flags,
            close_fds=True,
        )
        log("已拉起后端进程")

    deadline = time.time() + 25
    while time.time() < deadline:
        if port_open():
            log(f"端口就绪（{round(25 - (deadline - time.time()), 1)}s）")
            break
        time.sleep(0.3)
    else:
        log("等待 25 秒仍未监听，放弃打开浏览器；见 server.log")
        return

    webbrowser.open(URL)
    log("已打开浏览器")


if __name__ == "__main__":
    try:
        main()
    except Exception as e:
        log(f"异常：{e!r}")
