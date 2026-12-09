#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
PY 启动器 · 可视化控制台（本地网页版）

纯标准库实现：起一个只监听 127.0.0.1 的 HTTP 服务，自动打开浏览器。
项目以卡片列出，点「运行」即复用 py_launcher.py 的完整四步流程，
日志实时回传页面；开关变成勾选框，不用记任何命令。

不依赖 tkinter / PyQt / 联网 —— 内置 embeddable Python 可直接跑。
"""
from __future__ import annotations

import hashlib
import itertools
import json
import os
import re
import shlex
import shutil
import signal
import subprocess
import sys
import threading
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse
from urllib.request import urlopen

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))
import py_launcher as L  # noqa: E402  （复用同一套项目发现/入口识别逻辑）

IS_WIN = os.name == "nt"
HTML_FILE = HERE / "web_ui.html"
STATE_DIR = HERE / ".state"
SETTINGS_FILE = STATE_DIR / "ui_settings.json"
PORT_FILE = STATE_DIR / "ui.port"
CREATE_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0) if IS_WIN else 0

DEFAULT_SETTINGS = {
    "isolate": False,
    "offline": False,
    "force": False,
    "index": "",
    "extra": "",
    "pinned": [],          # 通过「选择文件夹」加进来的外部项目路径
}

_ids = itertools.count(1)
_lock = threading.Lock()
_runs: dict[int, "Runner"] = {}
_server: ThreadingHTTPServer | None = None
_browser_url = ""


# ---------------------------------------------------------------- 设置

def load_settings() -> dict:
    try:
        data = json.loads(SETTINGS_FILE.read_text(encoding="utf-8"))
        merged = {**DEFAULT_SETTINGS, **{k: data[k] for k in DEFAULT_SETTINGS if k in data}}
    except (OSError, ValueError, TypeError):
        merged = dict(DEFAULT_SETTINGS)
    if not isinstance(merged.get("pinned"), list):
        merged["pinned"] = []
    merged["pinned"] = [str(x) for x in merged["pinned"] if str(x).strip()]
    return merged


def save_settings(data: dict) -> dict:
    merged = load_settings()
    for k, default in DEFAULT_SETTINGS.items():
        if k not in data:
            continue
        v = data[k]
        if isinstance(default, bool):
            merged[k] = bool(v)
        elif isinstance(default, list):
            if isinstance(v, list):
                merged[k] = [str(x).strip() for x in v if str(x).strip()]
        else:
            merged[k] = str(v).strip()
    STATE_DIR.mkdir(parents=True, exist_ok=True)
    SETTINGS_FILE.write_text(json.dumps(merged, ensure_ascii=False, indent=2), encoding="utf-8")
    return merged


def pinned_paths() -> list[str]:
    return [str(Path(s).resolve()) for s in load_settings()["pinned"] if Path(s).is_dir()]


def pin_project(raw: str) -> dict:
    p = Path(raw.strip().strip('"'))
    if not p.is_dir():
        return {"ok": False, "error": "文件夹不存在，请重新选择"}
    resolved = str(p.resolve())
    current = load_settings()["pinned"]
    current = [s for s in current if Path(s).is_dir() and Path(s).resolve() != p.resolve()]
    current.append(resolved)
    save_settings({"pinned": current})
    return {"ok": True, "path": resolved, "name": p.name}


def unpin_project(raw: str) -> dict:
    p = Path(raw.strip().strip('"')).resolve()
    current = [s for s in load_settings()["pinned"]
               if Path(s).is_dir() and Path(s).resolve() != p]
    save_settings({"pinned": current})
    return {"ok": True}


def pick_folder() -> dict:
    """弹 Windows 原生文件夹选择框，避免让小白手打路径。"""
    if not IS_WIN:
        return {"ok": False, "error": "当前系统不支持弹窗选择，请在下方粘贴路径"}
    ps = (
        "[Console]::OutputEncoding=[System.Text.Encoding]::UTF8; "
        "Add-Type -AssemblyName System.Windows.Forms; "
        "$d=New-Object System.Windows.Forms.FolderBrowserDialog; "
        "$d.Description='Select a Python project folder'; "
        "$d.ShowNewFolderButton=$false; "
        "if($d.ShowDialog() -eq [System.Windows.Forms.DialogResult]::OK){Write-Output $d.SelectedPath}"
    )
    try:
        out = subprocess.check_output(
            ["powershell", "-NoProfile", "-STA", "-Command", ps],
            timeout=180, stderr=subprocess.DEVNULL, creationflags=CREATE_NO_WINDOW,
        ).decode("utf-8", "replace")
    except (OSError, subprocess.SubprocessError) as exc:
        return {"ok": False, "error": f"打开选择窗口失败：{exc}"}
    path = out.strip().splitlines()[-1].strip() if out.strip() else ""
    if not path or not Path(path).is_dir():
        return {"ok": False, "error": "未选择文件夹（或已取消）"}
    return {"ok": True, "path": str(Path(path).resolve())}


# ---------------------------------------------------------------- 项目扫描

def _dep_installed(project: Path) -> bool:
    """粗略判断依赖是否已装过（用于卡片上的状态标签）。"""
    req = L.find_requirements(project)
    if req is None:
        return True
    key = hashlib.sha256(str(project.resolve()).encode("utf-8")).hexdigest()[:8]
    candidates = [
        L.PORTABLE_STATE / f"{project.name}-{key}.sha256",
        L.LOCAL_STATE / f"{project.name}-{key}.sha256",
        project / ".pydeps" / ".req.sha256",
        project / ".venv" / ".py_launcher_req.sha256",
    ]
    return any(p.is_file() for p in candidates)


def _req_count(project: Path) -> int:
    req = L.find_requirements(project)
    if not req:
        return 0
    try:
        return sum(1 for line in req.read_text(encoding="utf-8", errors="replace").splitlines()
                   if line.strip() and not line.strip().startswith("#"))
    except OSError:
        return 0


def scan_projects() -> list[dict]:
    with _lock:
        busy = {r.project: rid for rid, r in _runs.items() if not r.finished}
        done = {r.project: (rid, r.exit_code, r.stopped) for rid, r in _runs.items() if r.finished}
    pinned = pinned_paths()
    pinned_set = {x.lower() for x in pinned}
    paths = [p.resolve() for p in L.discover_projects()]
    seen = {str(p).lower() for p in paths}
    for raw in pinned:                       # 「选择文件夹」加进来的外部项目
        p = Path(raw)
        if p.is_dir() and str(p).lower() not in seen:
            seen.add(str(p).lower())
            paths.append(p)
    result = []
    for p in paths:
        files = [f for f in L.iter_py_files(p) if f.name not in L.INTERNAL_PY]
        entries = [L.display(f, p) for f in files[:40]]
        guess = L.guess_entry(p)
        suggested = L.display(guess, p) if guess else (entries[0] if entries else "")
        entry_list = entries if entries else ([suggested] if suggested else [])
        if suggested and suggested not in entry_list:
            entry_list = [suggested, *entry_list]
        rid = busy.get(str(p))
        item = {
            "name": p.name,
            "path": str(p),
            "suggested": suggested,
            "entries": entry_list,
            "requirements": L.find_requirements(p) is not None,
            "req_count": _req_count(p),
            "installed": _dep_installed(p),
            "running": rid is not None,
            "run_id": rid,
            "last_exit": done.get(str(p), (None, None, False))[1],
            "last_stopped": done.get(str(p), (None, None, False))[2],
            "pinned": str(p).lower() in pinned_set,
        }
        result.append(item)
    return result


# ---------------------------------------------------------------- 运行任务

class Runner:
    def __init__(self, project: Path, entry: str, settings: dict):
        self.id = next(_ids)
        self.project = str(project)
        self.name = project.name
        self.entry = entry
        self.lines: list[str] = []
        self.finished = False
        self.exit_code: int | None = None
        self.stopped = False          # 用户主动点「停止」，不算程序出错
        self.proc: subprocess.Popen | None = None
        self.lock = threading.Lock()
        self._start(project, entry, settings)

    def append(self, text: str):
        if len(text) > 4000:
            text = text[:4000] + " …（本行过长已截断）"
        with self.lock:
            self.lines.append(text)
            if len(self.lines) > 2000:
                del self.lines[:len(self.lines) - 2000]

    def _start(self, project: Path, entry: str, settings: dict):
        # 必须用带控制台的 python.exe：若控制台被 pythonw.exe 拉起，
        # sys.executable 会变成 pythonw，子进程的 print 会全部丢失。
        cli_py = (L.PORTABLE_ROOT / "python.exe") if IS_WIN and (L.PORTABLE_ROOT / "python.exe").is_file() \
            else Path(sys.executable)
        cmd = [str(cli_py), "-u", str(HERE / "py_launcher.py"), str(project)]
        if entry:
            cmd += ["--entry", entry]
        extra = str(settings.get("extra", "")).strip()
        if extra:
            try:
                parts = shlex.split(extra, posix=not IS_WIN)
            except ValueError:
                parts = extra.split()
            if parts:
                cmd += ["--", *parts]

        env = os.environ.copy()
        env.update({
            "PYTHONUNBUFFERED": "1",
            "PYTHONUTF8": "1",
            "PYTHONIOENCODING": "utf-8",
            "PY_LAUNCHER_UI_CHILD": "1",
        })
        for flag, key in (("isolate", "PY_LAUNCHER_ISOLATE"),
                          ("offline", "PY_LAUNCHER_OFFLINE"),
                          ("force", "PY_LAUNCHER_FORCE_INSTALL")):
            if settings.get(flag):
                env[key] = "1"
            else:
                env.pop(key, None)
        if str(settings.get("index", "")).strip():
            env["PY_LAUNCHER_INDEX"] = str(settings["index"]).strip()
        else:
            env.pop("PY_LAUNCHER_INDEX", None)
        self.append(f"[控制台] 启动项目：{project.name}")
        self.append(f"[控制台] $ {L.fmt_cmd(cmd)}")
        popen_kw = {} if IS_WIN else {"start_new_session": True}
        try:
            self.proc = subprocess.Popen(
                cmd, cwd=str(project), env=env,
                stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                text=True, encoding="utf-8", errors="replace", bufsize=1,
                **popen_kw,
            )
        except OSError as exc:
            self.append(f"[错误] 无法启动：{exc}")
            self.finished, self.exit_code = True, 5
            return

        threading.Thread(target=self._reader, daemon=True).start()

    def _reader(self):
        try:
            assert self.proc is not None and self.proc.stdout is not None
            for line in self.proc.stdout:
                self.append(line.rstrip("\r\n"))
        except (OSError, ValueError) as exc:
            self.append(f"[提示] 日志读取中断：{exc}")
        finally:
            try:
                rc = self.proc.wait(timeout=3) if self.proc else 5
            except subprocess.TimeoutExpired:
                rc = -1
            already = self._mark_finished(0 if self.stopped else rc)
            if not already:
                if self.stopped:
                    self.append("[控制台] 已手动停止程序  ■")
                else:
                    self.append(f"[控制台] 进程结束，退出码 {rc}"
                                + ("  ✔" if rc == 0 else "  （非零退出，请查看上方日志）"))

    def _mark_finished(self, rc: int | None) -> bool:
        """返回 True 表示此前已结束，避免重复写入日志。"""
        with self.lock:
            already = self.finished
            if not already:
                self.finished, self.exit_code = True, rc
        return already

    def stop(self):
        p = self.proc
        if not p or self.finished:
            return False
        self.stopped = True
        self.append("[控制台] 正在停止程序…")
        try:
            if IS_WIN:
                # /T 连子进程树一起结束；否则 GUI/用户程序会残留并占着输出管道
                subprocess.run(["taskkill", "/F", "/T", "/PID", str(p.pid)],
                               capture_output=True, timeout=10)
            else:
                try:
                    os.killpg(os.getpgid(p.pid), signal.SIGTERM)
                except (ProcessLookupError, PermissionError, OSError):
                    p.terminate()
                try:
                    p.wait(timeout=2)
                except subprocess.TimeoutExpired:
                    try:
                        os.killpg(os.getpgid(p.pid), signal.SIGKILL)
                    except (ProcessLookupError, PermissionError, OSError):
                        p.kill()
        except (OSError, subprocess.SubprocessError) as exc:
            self.append(f"[提示] 停止时出错：{exc}")

        # 兜底：极端情况下输出管道未关闭，也要让页面状态收敛，不一直转圈
        def _force():
            if not self._mark_finished(0):
                self.append("[控制台] 已手动停止（子进程未及时退出，已强制结束）  ■")
        threading.Timer(2.5, _force).start()
        return True

    def snapshot(self, since: int) -> dict:
        with self.lock:
            chunk = self.lines[since:]
            nxt = len(self.lines)
            finished, rc = self.finished, self.exit_code
        return {"id": self.id, "name": self.name, "entry": self.entry,
                "project": self.project, "lines": chunk, "next": nxt,
                "finished": finished, "exit_code": rc, "stopped": self.stopped}


def latest_run_id() -> int | None:
    with _lock:
        return max(_runs) if _runs else None


def start_run(payload: dict) -> dict:
    path = Path(str(payload.get("path", "")).strip().strip('"'))
    if not path.is_dir():
        return {"ok": False, "error": "项目文件夹不存在，请点「刷新列表」或检查路径"}
    entry = str(payload.get("entry", "")).strip()
    settings = save_settings(payload)
    with _lock:
        busy = [r for r in _runs.values() if not r.finished and r.project == str(path.resolve())]
    if busy:
        return {"ok": False, "error": "这个项目正在运行中，请先点「停止」", "run_id": busy[0].id}
    r = Runner(path.resolve(), entry, settings)
    with _lock:
        _runs[r.id] = r
        if len(_runs) > 12:
            for old in sorted(_runs)[:len(_runs) - 12]:
                if _runs[old].finished:
                    _runs.pop(old, None)
    return {"ok": True, "run_id": r.id, "name": r.name}


# ---------------------------------------------------------------- 依赖维护

OTEL_CONSTRAINT = "opentelemetry-api<1.46.0"


def _project_busy(project: Path) -> bool:
    with _lock:
        return any(not r.finished and r.project == str(project.resolve())
                   for r in _runs.values())


def _allowed_project(project: Path) -> bool:
    """只允许维护控制台里列出的项目，避免接口被用来删改任意目录。"""
    try:
        key = str(project.resolve()).lower()
    except OSError:
        return False
    known = {str(p.resolve()).lower() for p in L.discover_projects()}
    known |= {p.lower() for p in pinned_paths()}
    return key in known


def _guard(project: Path, *, check_busy: bool = True) -> dict | None:
    """返回错误字典表示不允许操作，None 表示放行。"""
    if not project.is_dir():
        return {"ok": False, "error": "项目文件夹不存在"}
    if not _allowed_project(project):
        return {"ok": False, "error": "只能维护项目列表里的项目，请先点「刷新列表」"}
    if check_busy and _project_busy(project):
        return {"ok": False, "error": "这个项目正在运行，请先点「停止」"}
    return None


def _req_path(project: Path) -> Path:
    req = L.find_requirements(project)
    return req if req is not None else project / "requirements.txt"


def clean_deps(project: Path) -> dict:
    """清掉该项目的独立依赖目录 + 所有依赖指纹，下次运行会重新安装。"""
    denied = _guard(project)
    if denied:
        return denied

    removed: list[str] = []
    for d in (project / ".pydeps", project / ".pip_tmp"):
        if d.is_dir():
            shutil.rmtree(d, ignore_errors=True)
            removed.append(d.name + ("（项目独立依赖）" if d.name == ".pydeps" else "（临时目录）"))

    key = hashlib.sha256(str(project.resolve()).encode("utf-8")).hexdigest()[:8]
    markers = [
        L.PORTABLE_STATE / f"{project.name}-{key}.sha256",
        L.LOCAL_STATE / f"{project.name}-{key}.sha256",
        project / ".venv" / ".py_launcher_req.sha256",
        project / ".py_launcher_req.sha256",
    ]
    for f in markers:
        try:
            if f.is_file():
                f.unlink()
                removed.append(f.name)
        except OSError:
            pass
    return {"ok": True, "removed": removed,
            "message": "已清理，下次点「▶ 运行」会重新按 requirements.txt 安装"}


def fix_otel(project: Path) -> dict:
    """
    修复 fastapi 0.165.x + opentelemetry-api 1.46.0 的已知不兼容：
    在 requirements.txt 里给 opentelemetry-api 加上限，并清理依赖触发重装。
    """
    denied = _guard(project)
    if denied:
        return denied

    req = _req_path(project)
    try:
        text = req.read_text(encoding="utf-8", errors="replace") if req.is_file() else ""
        # 先备份，改坏了还能还原
        if req.is_file():
            shutil.copyfile(req, req.with_name(req.name + ".bak"))
        lines = text.splitlines()
        idx = next((i for i, line in enumerate(lines)
                    if re.match(r"\s*opentelemetry[-_]api\b", line, re.I)), None)
        if idx is None:
            lines += ["", "# 由 PY 启动器添加：FastAPI 0.165.x 与 opentelemetry-api 1.46.0 不兼容",
                      OTEL_CONSTRAINT]
            action = "已追加版本约束"
        else:
            lines[idx] = OTEL_CONSTRAINT
            action = "已替换原有约束"
        req.write_text("\n".join(lines).rstrip() + "\n", encoding="utf-8")
    except OSError as exc:
        return {"ok": False, "error": f"无法修改 requirements.txt：{exc}"}

    cleaned = clean_deps(project)
    return {"ok": True, "action": action, "constraint": OTEL_CONSTRAINT,
            "backup": str(req.with_name(req.name + ".bak")),
            "removed": cleaned.get("removed", []),
            "message": f"{action} {OTEL_CONSTRAINT}，并已清理依赖；请重新点「▶ 运行」"}


def open_requirements(project: Path) -> dict:
    """用系统默认程序打开项目的 requirements.txt（没有就先创建一个）。"""
    denied = _guard(project, check_busy=False)
    if denied:
        return denied
    req = _req_path(project)
    try:
        existed = req.is_file()
        if not existed:
            req.write_text("# 每行写一个依赖，例如：\n# requests>=2.31\n", encoding="utf-8")
        if IS_WIN:
            os.startfile(str(req))  # type: ignore[attr-defined]
        elif sys.platform == "darwin":
            subprocess.Popen(["open", str(req)])
        else:
            subprocess.Popen(["xdg-open", str(req)])
        return {"ok": True, "path": str(req), "created": not existed}
    except (OSError, AttributeError) as exc:
        return {"ok": False, "error": f"无法打开：{exc}"}


# ---------------------------------------------------------------- 打开文件夹

def open_folder(target: str, path: str = "") -> dict:
    allowed = {
        "launcher": HERE,
        "portable": L.PORTABLE_ROOT,
        "wheels": L.OFFLINE_WHEELS,
        "apps": HERE / "apps",
    }
    p = allowed.get(target)
    if p is None:
        if not path:
            return {"ok": False, "error": "未指定路径"}
        p = Path(path)
        if not p.is_dir():
            return {"ok": False, "error": "文件夹不存在"}
    if not p.is_dir():
        return {"ok": False, "error": "文件夹不存在"}
    try:
        if IS_WIN:
            os.startfile(str(p))  # type: ignore[attr-defined]
        elif sys.platform == "darwin":
            subprocess.Popen(["open", str(p)])
        else:
            subprocess.Popen(["xdg-open", str(p)])
        return {"ok": True, "path": str(p)}
    except (OSError, AttributeError) as exc:
        return {"ok": False, "error": f"无法打开文件夹：{exc}"}


# ---------------------------------------------------------------- HTTP

class Handler(BaseHTTPRequestHandler):
    server_version = "PYLauncherUI/1.0"

    def log_message(self, fmt, *args):
        pass  # 静默，避免控制台刷屏

    def _send(self, body: bytes, ctype: str, status: int = 200):
        self.send_response(status)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        try:
            self.wfile.write(body)
        except (BrokenPipeError, ConnectionResetError):
            pass

    def _json(self, obj, status: int = 200):
        self._send(json.dumps(obj, ensure_ascii=False).encode("utf-8"),
                   "application/json; charset=utf-8", status)

    def _body(self) -> dict:
        try:
            n = int(self.headers.get("Content-Length", 0))
            return json.loads(self.rfile.read(n).decode("utf-8")) if n else {}
        except (ValueError, TypeError):
            return {}

    def do_GET(self):
        u = urlparse(self.path)
        q = parse_qs(u.query)
        if u.path in ("/", "/index.html"):
            html = HTML_FILE.read_text(encoding="utf-8") if HTML_FILE.is_file() else \
                "<h1>缺少 web_ui.html</h1><p>请重新解压完整工具包。</p>"
            self._send(html.encode("utf-8"), "text/html; charset=utf-8")
        elif u.path == "/api/status":
            self._json({
                "ok": True,
                "launcher": str(HERE),
                "python": L.py_version(Path(sys.executable)),
                "executable": sys.executable,
                "portable": L.is_portable(),
                "portable_exists": (L.PORTABLE_ROOT / "python.exe").is_file(),
                "sitecustomize": (L.PORTABLE_ROOT / "Lib" / "site-packages" / "sitecustomize.py").is_file(),
                "offline_wheels": len(list(L.OFFLINE_WHEELS.glob("*.whl"))) if L.OFFLINE_WHEELS.is_dir() else 0,
                "project_count": len(L.discover_projects()),
                "url": _browser_url,
                "runs": [{"id": r.id, "name": r.name, "finished": r.finished,
                          "stopped": r.stopped, "exit_code": r.exit_code, "project": r.project}
                         for r in sorted(_runs.values(), key=lambda x: x.id)],
            })
        elif u.path == "/api/projects":
            self._json({"ok": True, "projects": scan_projects(), "launcher": str(HERE)})
        elif u.path == "/api/settings":
            self._json({"ok": True, "settings": load_settings()})
        elif u.path == "/api/logs":
            try:
                rid = int(q.get("id", [""])[0]) if q.get("id", [""])[0] else latest_run_id()
            except ValueError:
                rid = latest_run_id()
            try:
                since = max(0, int(q.get("since", ["0"])[0]))
            except ValueError:
                since = 0
            with _lock:
                r = _runs.get(rid) if rid is not None else None
            self._json(r.snapshot(since) if r else
                       {"id": rid, "name": "", "project": "", "lines": [],
                        "next": 0, "finished": True, "exit_code": None,
                        "stopped": False})
        elif u.path == "/favicon.ico":
            self._send(b"", "image/x-icon", 204)
        else:
            self._json({"ok": False, "error": "未知接口"}, 404)

    def do_POST(self):
        u = urlparse(self.path)
        body = self._body()
        if u.path == "/api/run":
            self._json(start_run(body))
        elif u.path == "/api/stop":
            rid = body.get("run_id")
            if rid is None:
                rid = latest_run_id()
            with _lock:
                r = _runs.get(int(rid)) if rid is not None else None
            self._json({"ok": bool(r and r.stop())} if r else
                       {"ok": False, "error": "没有正在运行的任务"})
        elif u.path == "/api/settings":
            self._json({"ok": True, "settings": save_settings(body)})
        elif u.path == "/api/clean":
            self._json(clean_deps(Path(str(body.get("path", "")).strip().strip('"'))))
        elif u.path == "/api/fix_otel":
            self._json(fix_otel(Path(str(body.get("path", "")).strip().strip('"'))))
        elif u.path == "/api/edit_req":
            self._json(open_requirements(Path(str(body.get("path", "")).strip().strip('"'))))
        elif u.path == "/api/pick":
            self._json(pick_folder())
        elif u.path == "/api/pin":
            self._json(pin_project(str(body.get("path", ""))))
        elif u.path == "/api/unpin":
            self._json(unpin_project(str(body.get("path", ""))))
        elif u.path == "/api/open":
            self._json(open_folder(str(body.get("target", "")), str(body.get("path", ""))))
        elif u.path == "/api/shutdown":
            self._json({"ok": True, "message": "控制台已关闭"})
            if _server:
                threading.Thread(target=_server.shutdown, daemon=True).start()
        else:
            self._json({"ok": False, "error": "未知接口"}, 404)


def _pick_port() -> ThreadingHTTPServer:
    last = None
    for port in range(18765, 18780):
        try:
            return ThreadingHTTPServer(("127.0.0.1", port), Handler)
        except OSError as exc:
            last = exc
    try:
        return ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    except OSError:
        raise RuntimeError(f"无法启动本地服务：{last}")


def _running_url() -> str:
    """若已有控制台在跑，返回它的地址，避免重复双击开出多个服务。"""
    try:
        port = int(PORT_FILE.read_text(encoding="utf-8").strip())
        with urlopen(f"http://127.0.0.1:{port}/api/status", timeout=1) as r:
            data = json.loads(r.read().decode("utf-8"))
        if data.get("ok") and data.get("launcher") == str(HERE):
            return f"http://127.0.0.1:{port}/"
    except (OSError, ValueError, TypeError, KeyError):
        pass
    return ""


def _open_browser(url: str) -> bool:
    if os.environ.get("PY_LAUNCHER_NO_BROWSER", "").strip() == "1":
        return False
    opened = False
    try:
        opened = bool(webbrowser.open(url))
    except Exception:
        pass
    if not opened and IS_WIN:
        try:
            os.startfile(url)  # type: ignore[attr-defined]
            opened = True
        except (OSError, AttributeError):
            pass
    return opened


def start_ui() -> int:
    """阻塞运行可视化控制台；返回退出码。"""
    global _server, _browser_url

    existing = _running_url()
    if existing:
        _open_browser(existing)
        print("\n  已有可视化控制台在运行，已为你切换到它：", flush=True)
        print(f"  {existing}\n", flush=True)
        return 0

    server = _pick_port()
    _server = server
    port = server.server_address[1]
    _browser_url = f"http://127.0.0.1:{port}/"
    STATE_DIR.mkdir(parents=True, exist_ok=True)
    PORT_FILE.write_text(str(port), encoding="utf-8")

    print("\n" + "=" * 64, flush=True)
    print("  PY 启动器 · 可视化控制台", flush=True)
    print("=" * 64, flush=True)
    print(f"  本机地址：{_browser_url}", flush=True)
    if os.environ.get("PY_LAUNCHER_NO_BROWSER", "").strip() == "1":
        print("  已按设置跳过自动打开浏览器，请手动访问上面的地址。", flush=True)
    else:
        print("  浏览器会自动打开；若没弹出，请手动复制上面的地址到浏览器。", flush=True)
    print("  用完点页面右上角「退出控制台」，或直接关掉本窗口。", flush=True)
    print("  （服务只监听 127.0.0.1，不对外网开放）", flush=True)
    print("=" * 64 + "\n", flush=True)

    if (os.environ.get("PY_LAUNCHER_NO_BROWSER", "").strip() != "1"
            and not _open_browser(_browser_url)):
        print("  浏览器未能自动打开，请手动访问上面的地址。", flush=True)

    try:
        server.serve_forever(poll_interval=0.3)
    except KeyboardInterrupt:
        print("\n  控制台已停止。", flush=True)
    finally:
        server.server_close()
        try:
            PORT_FILE.unlink(missing_ok=True)
        except OSError:
            pass
        for r in list(_runs.values()):
            if not r.finished:
                r.stop()
    return 0


if __name__ == "__main__":
    raise SystemExit(start_ui())
