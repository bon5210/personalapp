#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
PY 启动器 · 绿色便携版 v2

内置 Python 3.11 便携环境（python-portable/），所有 Python 项目文件夹直接放进
启动器目录（或 apps/ 子目录），双击「拖到这里运行.bat」即可选择运行：
  [1/4] 定位项目（拖拽 / 自动发现 / 命令行指定）
  [2/4] 确认运行环境（内置便携 Python，无需系统安装）
  [3/4] 按 requirements.txt 自动安装依赖（支持离线 wheel、SHA256 指纹跳过）
  [4/4] 找到入口 .py，以项目根目录为工作目录运行

命令行：
  python py_launcher.py [项目文件夹或 .py] [--entry main.py]
                        [--isolate] [--offline] [--force-install] [-- 程序参数]
"""
from __future__ import annotations

import argparse
import hashlib
import os
import shutil
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
SELF_NAME = Path(__file__).name
IS_WIN = os.name == "nt"

PORTABLE_ROOT = HERE / "python-portable"
OFFLINE_WHEELS = PORTABLE_ROOT / "offline-wheels"
PORTABLE_STATE = PORTABLE_ROOT / ".py_launcher_state"
LOCAL_STATE = HERE / ".state"

ENTRY_PRIORITY = ("main.py", "app.py", "run.py", "manage.py", "server.py", "__main__.py")
SKIP_DIRS = {
    ".venv", "venv", "env", ".env", ".git", ".hg", ".svn", "__pycache__",
    "node_modules", "site-packages", "Lib", "Scripts", "python-portable",
    "offline-wheels", ".pydeps", ".state", ".py_launcher_state",
    "build", "dist", ".idea", ".vscode", ".mypy_cache", ".pytest_cache", ".github",
}
# 扫描启动器目录时，这些是启动器自身的目录，不当作用户项目
INTERNAL_DIRS = {
    "apps", "python-portable", "offline-wheels", "Scripts", "Lib",
    ".state", ".py_launcher_state", "__pycache__", ".git", ".venv", "venv",
}
# 启动器自身的脚本：不能当成用户项目的入口，也不能据此把启动器根目录判成项目
INTERNAL_PY = {"py_launcher.py", "web_ui.py", "sitecustomize.py"}
REQ_NAMES = ("requirements.txt", "Requirements.txt", "REQUIREMENTS.TXT")


def step(n: int, text: str) -> None:
    print(f"\n[{n}/4] {text}", flush=True)


def info(text: str) -> None:
    print(f"    {text}", flush=True)


def warn(text: str) -> None:
    print(f"    [提示] {text}", flush=True)


def error(text: str) -> None:
    print(f"    [错误] {text}", flush=True)


def fmt_cmd(cmd: list[str]) -> str:
    return " ".join(f'"{c}"' if " " in c else c for c in cmd)


def run(cmd: list[str], *, cwd: Path | None = None,
        env: dict | None = None, timeout: int | None = None,
        quiet: bool = False) -> int:
    if not quiet:
        info("$ " + fmt_cmd(cmd))
    try:
        return subprocess.run(
            cmd, cwd=str(cwd) if cwd else None, env=env, timeout=timeout,
            capture_output=quiet, text=quiet,
        ).returncode
    except subprocess.TimeoutExpired:
        if not quiet:
            error(f"命令超时（{timeout} 秒）：{cmd[0]}")
        return 124
    except OSError as exc:
        if not quiet:
            error(f"无法执行命令：{exc}")
        return 1


def venv_python(vdir: Path) -> Path:
    return vdir / ("Scripts/python.exe" if IS_WIN else "bin/python")


def py_version(py: Path) -> str:
    try:
        out = subprocess.check_output(
            [str(py), "-c", "import sys;print('%d.%d.%d' % sys.version_info[:3])"],
            text=True, timeout=20,
        )
        return out.strip()
    except Exception:
        return "未知"


def is_portable() -> bool:
    """当前是否由内置的便携 Python 启动。"""
    if os.environ.get("PY_LAUNCHER_PORTABLE", "").strip() == "1":
        return True
    try:
        return Path(sys.executable).resolve().parent == PORTABLE_ROOT.resolve()
    except OSError:
        return False


def state_dir(portable: bool) -> Path:
    d = PORTABLE_STATE if portable else LOCAL_STATE
    d.mkdir(parents=True, exist_ok=True)
    return d


def venv_failed_flag(project: Path) -> Path:
    return project.parent / ".py_launcher_venv_failed"


# ---------------------------------------------------------------- 环境

def ensure_venv(base: Path, vdir: Path, project: Path) -> Path:
    """建立或复用 .venv；失败/超时则回退基础 Python（便携版本身不走这里）。"""
    vp = venv_python(vdir)
    flag = venv_failed_flag(project)
    if flag.is_file():
        info("检测到上次虚拟环境创建失败，本次直接使用基础 Python")
        return base
    if vdir.exists() and not vp.is_file():
        shutil.rmtree(vdir, ignore_errors=True)
    if not vp.is_file():
        info(f"创建虚拟环境：{vdir}")
        vdir.parent.mkdir(parents=True, exist_ok=True)
        rc = run([str(base), "-m", "venv", str(vdir)], timeout=180)
        if rc != 0 or not venv_python(vdir).is_file():
            shutil.rmtree(vdir, ignore_errors=True)
            try:
                flag.write_text("venv unavailable; fallback to base python\n", encoding="utf-8")
            except OSError:
                pass
            warn("虚拟环境创建失败/超时，已回退为基础 Python")
            return base
        info("虚拟环境就绪")
    else:
        info(f"复用已有虚拟环境：{vdir}")
    return venv_python(vdir)


# ---------------------------------------------------------------- 依赖

def find_requirements(project: Path) -> Path | None:
    return next((project / n for n in REQ_NAMES if (project / n).is_file()), None)


def dep_layout(project: Path, *, portable: bool, venv_active: bool,
               vdir: Path, isolate: bool) -> tuple[Path | None, Path]:
    """返回 (依赖安装目标目录 or None, 指纹文件路径)。"""
    key = hashlib.sha256(str(project.resolve()).encode("utf-8")).hexdigest()[:8]
    if isolate:
        d = project / ".pydeps"
        return d, d / ".req.sha256"
    if venv_active:
        # 指纹必须跟着 .venv，删掉 .venv 重装时才会重新装依赖
        return None, vdir / ".py_launcher_req.sha256"
    return None, state_dir(portable) / f"{project.name}-{key}.sha256"


def install_requirements(py: Path, project: Path, deps_dir: Path | None,
                         marker: Path, *, force: bool, offline: bool) -> bool:
    req = find_requirements(project)
    if req is None:
        info("未发现 requirements.txt，跳过依赖安装")
        return True

    info(f"依赖清单：{req.name}")
    if run([str(py), "-m", "pip", "--version"]) != 0:
        info("pip 不可用，尝试 ensurepip 修复…")
        run([str(py), "-m", "ensurepip", "--upgrade"])

    digest = hashlib.sha256(req.read_bytes()).hexdigest()
    if not force and marker.is_file():
        try:
            if marker.read_text(encoding="utf-8").strip() == digest:
                info("requirements.txt 未变化，跳过安装（--force-install 可强制重装）")
                return True
        except OSError:
            pass

    wheels_ok = OFFLINE_WHEELS.is_dir() and any(OFFLINE_WHEELS.glob("*.whl"))
    base_cmd = [str(py), "-m", "pip", "install", "-r", str(req),
                "--no-warn-script-location", "--disable-pip-version-check"]

    # --target 时 pip 会先解包到临时目录再 move 过去：把临时目录放在同一盘，
    # 避免跨设备/权限问题；同时允许覆盖上次失败留下的残留。
    pip_env = os.environ.copy()
    tmp_dir = None
    if deps_dir:
        deps_dir.mkdir(parents=True, exist_ok=True)
        base_cmd += ["--target", str(deps_dir), "--upgrade"]
        # pip 解包到临时目录后再 move 到 --target：把临时目录放在同盘，
        # 避免跨设备移动失败；联网时禁用 HTTP 缓存，避免缓存落到项目盘。
        tmp_dir = deps_dir.parent / ".pip_tmp"
        tmp_dir.mkdir(parents=True, exist_ok=True)
        for key in ("TMPDIR", "TEMP", "TMP"):
            pip_env[key] = str(tmp_dir)
    if wheels_ok:
        base_cmd += ["--find-links", str(OFFLINE_WHEELS)]
        info(f"附带离线 wheel：{OFFLINE_WHEELS.name}/")

    index = os.environ.get("PY_LAUNCHER_INDEX", "").strip()
    online_cmd = list(base_cmd) + ["--retries", "2"]
    if deps_dir:
        online_cmd += ["--no-cache-dir"]
    if index:
        online_cmd += ["-i", index]
        info(f"使用镜像源：{index}")
    offline_cmd = list(base_cmd) + ["--no-index", "--retries", "0", "--timeout", "5"]

    # 有离线 wheel 就先纯离线装一次：断网也能秒装，本地缺包再回退联网
    try:
        if wheels_ok:
            if offline:
                info("已启用离线模式，仅从本地 wheel 安装")
                ok = run(offline_cmd, cwd=project, env=pip_env) == 0
            elif run(offline_cmd, cwd=project, env=pip_env, quiet=True) == 0:
                info("已由离线 wheel 完成安装（未联网）")
                ok = True
            else:
                info("离线 wheel 不满足全部依赖，转为联网安装…")
                ok = run(online_cmd, cwd=project, env=pip_env) == 0
        elif offline:
            error("离线模式下 offline-wheels/ 里没有任何 .whl，无法安装依赖。")
            ok = False
        else:
            ok = run(online_cmd, cwd=project, env=pip_env) == 0
    finally:
        if tmp_dir:
            shutil.rmtree(tmp_dir, ignore_errors=True)
    if ok:
        try:
            marker.parent.mkdir(parents=True, exist_ok=True)
            marker.write_text(digest, encoding="utf-8")
        except OSError:
            pass
        info("依赖安装完成")
    else:
        error("依赖安装失败，请检查网络、包名拼写，或把对应 .whl 放进 offline-wheels/。")
    return ok


# ---------------------------------------------------------------- 入口

def iter_py_files(project: Path):
    """递归找 .py，遍历时直接剪掉 .venv / site-packages 等大目录（比 rglob 快很多）。"""
    found: list[Path] = []
    for root, dirs, files in os.walk(project):
        dirs[:] = [d for d in dirs if d not in SKIP_DIRS and not d.startswith(".")]
        for name in files:
            if name.endswith(".py"):
                found.append(Path(root) / name)
    for path in sorted(found):
        yield path


def display(entry: Path, project: Path) -> str:
    try:
        return str(entry.relative_to(project))
    except ValueError:
        return str(entry)


def guess_entry(project: Path) -> Path | None:
    """不交互地猜入口；猜不出返回 None。"""
    for name in ENTRY_PRIORITY:
        p = project / name
        if p.is_file():
            return p
    files = [p for p in iter_py_files(project) if p.name not in INTERNAL_PY]
    roots = [p for p in files if p.parent == project]
    if len(roots) == 1:
        return roots[0]
    if len(files) == 1:
        return files[0]
    return None


def find_entry(project: Path, explicit: str | None) -> Path | None:
    if explicit:
        p = Path(explicit)
        if not p.is_absolute():
            p = project / p
        if p.is_file():
            return p.resolve()
        error(f"指定的入口文件不存在：{explicit}")
        return None

    guessed = guess_entry(project)
    if guessed:
        return guessed

    files = [p for p in iter_py_files(project) if p.name not in INTERNAL_PY]
    if not files:
        error("项目里没有找到任何 .py 文件。")
        return None
    shown = files[:30]
    print("\n    发现多个 .py，请选择入口：", flush=True)
    for i, p in enumerate(shown, 1):
        print(f"      {i:2d}. {display(p, project)}", flush=True)
    if len(files) > len(shown):
        print(f"      （仅列出前 {len(shown)} 个，共 {len(files)} 个；可用 --entry 指定）", flush=True)
    try:
        raw = input("    输入序号（直接回车用第 1 个）：").strip()
        idx = int(raw) if raw else 1
    except (ValueError, EOFError):
        idx = 1
    return shown[max(1, min(idx, len(shown))) - 1]


# ---------------------------------------------------------------- 项目发现

def looks_like_project(d: Path) -> bool:
    if any((d / n).is_file() for n in REQ_NAMES):
        return True
    return any(p.name not in INTERNAL_PY for p in iter_py_files(d))


def discover_projects() -> list[Path]:
    """扫描启动器目录与 apps/ 下的项目文件夹。"""
    own = [p for p in HERE.glob("*.py") if p.name not in INTERNAL_PY]
    if own:
        return [HERE]

    found: list[Path] = []
    seen: set[str] = set()
    for base in (HERE / "apps", HERE):
        if not base.is_dir():
            continue
        for d in sorted(base.iterdir()):
            if not d.is_dir() or d.name in INTERNAL_DIRS or d.name.startswith("."):
                continue
            if not looks_like_project(d):
                continue
            key = str(d.resolve()).lower()
            if key in seen:
                continue
            seen.add(key)
            found.append(d.resolve())
    return found


# ---------------------------------------------------------------- 主流程

def main() -> int:
    parser = argparse.ArgumentParser(
        description="PY 启动器（便携版）：项目放进本目录，双击 bat 选一个即可运行")
    parser.add_argument("project", nargs="?", help="项目文件夹或 .py 文件（拖拽时自动传入）")
    parser.add_argument("--entry", help="指定入口 .py（相对项目根目录）")
    parser.add_argument("--isolate", action="store_true", help="依赖装到项目内 .pydeps/，与其他项目隔离")
    parser.add_argument("--offline", action="store_true", help="完全离线，只用 offline-wheels/ 里的包")
    parser.add_argument("--no-venv", action="store_true", help="（系统 Python 时生效）不建虚拟环境")
    parser.add_argument("--force-install", action="store_true", help="强制重装 requirements.txt")
    parser.add_argument("--ui", action="store_true", help="打开可视化控制台（浏览器点选运行）")
    parser.add_argument("--cli", action="store_true", help="强制使用命令行模式（默认双击由 bat 决定）")
    args, extra = parser.parse_known_args()
    if extra and extra[0] == "--":
        extra = extra[1:]

    # 可视化模式：起本地网页控制台，由页面上的按钮调用本脚本完成实际运行
    if args.ui and not args.cli:
        ui_py = HERE / "web_ui.py"
        ui_html = HERE / "web_ui.html"
        missing = [p.name for p in (ui_py, ui_html) if not p.is_file()]
        if missing:
            error("可视化文件不全。请把补丁包解压到下面这个目录（文件要和 py_launcher.py 并排）：")
            error(f"  {HERE}")
            error(f"  缺少：{', '.join(missing)}")
            return 6

        # 内置 embeddable Python 由 python311._pth 决定 sys.path：它只含
        # python-portable\ 下的目录，既不含「启动器根目录」，也不会把正在
        # 运行的脚本所在目录加进来，所以 `import web_ui` 必然失败。
        # 这里显式插入根目录，再按绝对路径加载，与系统 Python 行为一致。
        if str(HERE) not in sys.path:
            sys.path.insert(0, str(HERE))
        try:
            import importlib.util
            spec = importlib.util.spec_from_file_location("web_ui", str(ui_py))
            if spec is None or spec.loader is None:
                raise ImportError("无法创建 web_ui 模块规格")
            mod = importlib.util.module_from_spec(spec)
            sys.modules["web_ui"] = mod
            spec.loader.exec_module(mod)
        except Exception as exc:
            error(f"可视化模块加载失败：{exc}")
            error(f"请确认 {ui_py.name} / {ui_html.name} 与 py_launcher.py 在同一目录")
            return 6
        return mod.start_ui()

    print("=" * 64, flush=True)
    print("  PY 启动器  ·  内置 Python 3.11 便携环境 / 自动安装依赖", flush=True)
    print("=" * 64, flush=True)
    info(f"启动器目录：{HERE}")

    # [1/4] 定位项目
    step(1, "定位项目")
    entry_override = args.entry
    if args.project:
        target = Path(args.project.strip().strip('"'))
        if not target.exists():
            error(f"路径不存在：{target}")
            return 2
        if target.is_file():
            if target.suffix.lower() != ".py":
                error("请拖入项目文件夹，或直接拖入 .py 文件。")
                return 2
            project = target.parent.resolve()
            entry_override = str(target.resolve())
        else:
            project = target.resolve()
    else:
        projects = discover_projects()
        if not projects:
            error("没有找到可运行的项目。")
            info("把 Python 项目文件夹放进本目录（或 apps\\），再双击 bat；")
            info("也可以把文件夹直接拖到 bat 图标上。")
            return 2
        if len(projects) == 1:
            project = projects[0]
            info(f"自动选中：{project}")
        else:
            print("    发现多个项目，请选择：", flush=True)
            for i, p in enumerate(projects, 1):
                guess = guess_entry(p)
                label = display(guess, p) if guess else "运行时选择"
                req = " [有 requirements]" if find_requirements(p) else ""
                print(f"      {i:2d}. {p.name}   → {label}{req}", flush=True)
            try:
                raw = input("    输入序号（直接回车用第 1 个，q 退出）：").strip()
                if raw.lower() in ("q", "quit", "exit", "0"):
                    info("已取消。")
                    return 0
                idx = int(raw) if raw else 1
            except (ValueError, EOFError):
                idx = 1
            project = projects[max(1, min(idx, len(projects))) - 1]
            info(f"已选择：{project.name}")
    info(f"项目目录：{project}")

    # [2/4] 运行环境
    step(2, "准备运行环境")
    base = Path(sys.executable).resolve()
    portable = is_portable()
    no_venv = args.no_venv or os.environ.get("PY_LAUNCHER_NO_VENV", "") == "1"
    vdir = project / ".venv"
    venv_active = False
    if portable:
        py = base
        info(f"运行环境：内置便携 Python {py_version(base)}  ✔ 无需系统 Python")
        info("依赖装入便携环境，本启动器内所有项目共用")
    elif no_venv:
        py = base
        info(f"运行环境：系统 Python {py_version(base)}（已关闭虚拟环境）")
    else:
        info(f"运行环境：系统 Python {py_version(base)}")
        py = ensure_venv(base, vdir, project)
        venv_active = py != base
    info(f"运行解释器：{py}")

    # [3/4] 依赖
    step(3, "检查依赖 requirements.txt")
    isolate = (args.isolate
               or os.environ.get("PY_LAUNCHER_ISOLATE", "").strip() == "1"
               or (project / ".py_launcher_isolate").is_file())
    offline = args.offline or os.environ.get("PY_LAUNCHER_OFFLINE", "").strip() == "1"
    force = args.force_install or os.environ.get("PY_LAUNCHER_FORCE_INSTALL", "").strip() == "1"
    deps_dir, marker = dep_layout(project, portable=portable,
                                  venv_active=venv_active, vdir=vdir, isolate=isolate)
    if isolate:
        info("模式：项目独立依赖（.pydeps/，与其他项目互不干扰）")
    elif portable:
        info("模式：共享便携环境（装一次，所有项目都能用）")
    if not install_requirements(py, project, deps_dir, marker,
                                force=force, offline=offline):
        if sys.stdin.isatty():
            ans = input("    依赖未就绪，仍要尝试运行程序吗？[y/N] ").strip().lower()
            if ans not in ("y", "yes"):
                return 3
        else:
            return 3

    # [4/4] 启动
    step(4, "启动 PY 程序")
    entry = find_entry(project, entry_override)
    if entry is None:
        return 4
    info(f"入口文件：{display(entry, project)}")

    env = os.environ.copy()
    env["PYTHONUNBUFFERED"] = "1"
    env.setdefault("PYTHONIOENCODING", "utf-8")
    path_parts = [str(project)]
    if deps_dir and deps_dir.is_dir():
        path_parts.insert(0, str(deps_dir))
    path_parts.append(env.get("PYTHONPATH", ""))
    env["PYTHONPATH"] = os.pathsep.join(p for p in path_parts if p)

    # 便携版（embeddable）会忽略 PYTHONPATH，靠 sitecustomize.py 补 sys.path；
    # 系统 Python 模式则靠上面的 PYTHONPATH，双保险。
    env["PY_LAUNCHER_PROJECT"] = str(project)
    if deps_dir and deps_dir.is_dir():
        env["PY_LAUNCHER_DEPS"] = str(deps_dir)
    if portable and not (PORTABLE_ROOT / "Lib" / "site-packages" / "sitecustomize.py").is_file():
        warn("便携环境缺少 sitecustomize.py，项目内部模块（如 backend.*）可能无法 import")
    info(f"模块搜索路径：项目根目录 {project}" + (f" + {deps_dir.name}" if deps_dir else ""))

    cmd = [str(py), str(entry), *extra]
    info("$ " + fmt_cmd(cmd))
    print("-" * 64, flush=True)
    try:
        rc = subprocess.run(cmd, cwd=str(project), env=env).returncode
    except OSError as exc:
        error(f"启动失败：{exc}")
        return 5
    print("-" * 64, flush=True)
    if rc != 0:
        warn("程序以非零退出码结束。请先往上翻日志，看真正的报错行。")
        warn("若是缺少模块（ModuleNotFoundError），把包名写进项目的 requirements.txt 即可。")
    return rc


if __name__ == "__main__":
    try:
        rc = main()
    except KeyboardInterrupt:
        print("\n    已中断。", flush=True)
        sys.exit(130)
    # 中文结语由 Python 输出（bat 自身改纯 ASCII，避免中文 Windows 上
    # 无 BOM 的 UTF-8 批处理被按 GBK 解析成乱码甚至被当成命令执行）
    # UI 模式由浏览器页面收尾，命令行窗口不再重复打印。
    if "--ui" not in sys.argv:
        print()
        print("    把 Python 项目文件夹放进本目录（或 apps\\），双击 bat 即可选项目运行。", flush=True)
        print("    也可以把某个项目文件夹直接拖到本 bat 图标上。", flush=True)
        if rc != 0:
            print(f"    程序退出码：{rc}", flush=True)
    sys.exit(rc)
