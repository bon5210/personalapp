# PY 启动器 · 绿色便携版（可视化控制台）for Windows

**自带 Python 3.11 环境，不用在电脑上安装 Python，也不用记任何命令。** 把 Python 项目文件夹放进启动器目录，双击 `拖到这里运行.bat` 会自动打开一个浏览器页面：项目变成卡片，点「▶ 运行」就跑，日志实时滚动，开关是勾选框。每个项目的 `requirements.txt` 自动安装，装过的不会重复装。

整个文件夹可以拷到 U 盘、拷到另一台电脑，路径随便放，双击即用；页面只监听 `127.0.0.1`，断网也能用。

---

## 一、三步开始（小白版）

1. 解压到任意位置（路径带中文、带空格都可以）
2. 把你的 Python 项目文件夹**整个放进启动器目录**，例如：
   ```
   PY启动器/
   ├─ 拖到这里运行.bat
   ├─ 我的报表工具/     ← 你的项目
   ├─ 小爬虫/           ← 你的项目
   └─ apps/示例项目/    ← 自带的演示项目
   ```
3. 双击 `双击打开控制台.bat`（或 `拖到这里运行.bat`）→ 浏览器自动打开控制台 → 点项目卡片上的 **▶ 运行**

页面上方有「打开启动器文件夹」「➕ 选择文件夹」「刷新列表」三个按钮：把文件夹拖进启动器目录 → 点刷新 → 卡片就出现；项目在别处也不用拷，点「➕ 选择文件夹」会弹出 Windows 自带的文件夹选择框，选中后直接进列表（只是登记路径，**不会复制或删除你的文件**，「移除」按钮同理只从列表移除）。

> 首次建议先点自带的「示例项目」：它会从内置离线 wheel 安装 `colorama` 并打印绿色 `[OK]`，全程**不需要联网**。

**仍然保留两种方式**（老用户不受影响）：
- 把某个项目文件夹**直接拖到 bat 图标上** → 跳过页面，命令行窗口里直接跑并显示日志；
- 命令行 `python-portable\python.exe py_launcher.py <项目>`，或加 `--cli` 强制命令行模式。

可视化页面能做的事：选入口文件、同时跑多个项目、实时日志（按错误/提示/成功着色）、停止程序、勾选独立依赖/离线/强制重装、填 pip 镜像源、给程序传附加参数、弹窗选择外部项目文件夹、一键打开各个目录。每张卡片还有 **📝 清单**（用记事本直接改 `requirements.txt`）和 **🧹 清理**（删掉装好的旧依赖，下次运行按清单重装）。设置会自动记住；遇到常见报错，日志里会自动插一句**人话提示**，像「依赖版本打架」这类还会亮出 **🩹 一键修复** 按钮。

---

## 二、目录结构

```
PY启动器/
├─ 双击打开控制台.bat        ← 推荐入口：名字直白，双击开可视化 / 拖拽走命令行
├─ 拖到这里运行.bat          ← 同上（兼容老习惯：双击开可视化 / 拖拽走命令行）
├─ py_launcher.py             ← 核心脚本，也可命令行调用
├─ web_ui.py                  ← 可视化控制台服务（纯标准库，勿删）
├─ web_ui.html                ← 可视化控制台页面（勿删）
├─ README.md
├─ apps/
│  └─ 示例项目/
│     ├─ main.py
│     └─ requirements.txt     ← colorama>=0.4.6
├─ .state/
│  ├─ ui_settings.json        ← 页面上的勾选设置、外部项目路径（自动生成）
│  └─ ui.port                 ← 当前控制台端口，用于重复双击时复用已有窗口（自动生成）
├─ python-portable/           ← 【内置 Python 3.11.9 x64，勿删】
│  ├─ python.exe / pythonw.exe / python311.dll / python311.zip
│  ├─ python311._pth          ← 已启用 site，指向 Lib\site-packages
│  ├─ Lib/site-packages/      ← 已内置 pip 26.3 / setuptools / wheel
│  │  └─ sitecustomize.py     ← 路径补丁：让项目内 backend.* 等模块可被 import，勿删
│  ├─ Scripts/                ← pip 安装的命令行入口放这里
│  ├─ offline-wheels/         ← 离线包：colorama、opentelemetry-api 1.45.3 及其 typing-extensions（兼容修复用），可自行加 .whl
│  └─ .py_launcher_state/     ← 各项目的依赖指纹（可随时清空）
└─ .state/                    ← 依赖指纹 + 页面设置（自动生成）
```

项目里可能出现的额外产物：`.pydeps/`（隔离模式依赖）、`.venv/`（仅系统 Python 模式）、`.pip_tmp/`（装包临时目录，用完自动删）。都可以随时删除，下次启动自动重建。

---

## 三、它每次启动做了什么

| 步骤 | 行为 |
|---|---|
| 1/4 定位项目 | 页面上点卡片 / 拖拽路径 / 扫描启动器目录与 `apps\` 列编号 / 命令行指定 |
| 2/4 准备环境 | 直接用内置 `python-portable\python.exe`；**不需要系统 Python** |
| 3/4 检查依赖 | 读项目 `requirements.txt` → `pip install -r`；优先用 `offline-wheels\` 里的本地包，联网时也能装新包；**清单没变就整步跳过** |
| 4/4 启动程序 | 按 `main.py → app.py → run.py → manage.py → server.py → __main__.py → 唯一 .py → 列编号选` 找入口，**以项目根目录为工作目录**运行，窗口保留到程序退出 |

因为工作目录固定为项目根目录，`data/`、`templates/`、`static/` 这类相对路径资源和手动跑时完全一致；启动器还会把项目根目录加进 `PYTHONPATH`（便携版由 `sitecustomize.py` 补进 `sys.path`），项目内部的 `import` 不会出错。

**可视化页面不是另一套逻辑**：页面上的「运行」按钮只是替你拼好命令并调用同一个 `py_launcher.py`，所以四步流程、路径补丁、依赖指纹、隔离模式全都一致。页面只是把「敲序号 / 记参数」变成「点按钮 / 勾选项」，并把日志搬到浏览器里。

---

## 四、依赖的三种装法

### 1）共享（默认，推荐）
依赖装进 `python-portable\Lib\site-packages\`，**装一次，启动器里所有项目都能用**。省空间、省时间，适合大多数场景。

指纹按项目路径分别记录，A 项目装过的包不会让 B 项目跳过安装；改了任一项目的 `requirements.txt`，下次启动只重装那一个。

### 2）按项目隔离
如果两个项目要求同一包的不同版本（比如一个要 `numpy==1.24`、一个要 `numpy==2.x`），用隔离模式：

- 设环境变量 `PY_LAUNCHER_ISOLATE=1`，或
- 命令行加 `--isolate`，或
- 在项目文件夹里放一个空文件 `.py_launcher_isolate`

依赖会装到该项目的 `.pydeps\`，启动时优先加载它，各项目互不干扰。删掉 `.pydeps\` 即可清空。

### 3）完全离线
`offline-wheels\` 里放 `.whl` 文件，pip 会自动优先从这里取包：

- 内置了 `colorama`，示例项目断网也能跑通
- 想离线装别的包：在有网的机器上 `pip download 包名 -d python-portable\offline-wheels`，把生成的 `.whl`（连同依赖）拷进去
- 设 `PY_LAUNCHER_OFFLINE=1` 或加 `--offline` 可彻底禁用联网（`--no-index`），适合内网机器

联网环境下不设也能正常装任意新包；建议配国内镜像：
```bat
set PY_LAUNCHER_INDEX=https://pypi.tuna.tsinghua.edu.cn/simple
```

---

## 五、内置环境明细与边界

| 项 | 说明 |
|---|---|
| Python | **3.11.9，64 位 Windows embeddable 官方原版文件**（未改动 exe/dll）；这是可用镜像里提供 embeddable 包的最高 3.11 补丁版本，需要更高补丁可按第七节替换 |
| 自带组件 | pip 26.3、setuptools 84.2.1、wheel 0.48.0、ssl / sqlite3 / ctypes 等 |
| 不含 | `tkinter`、`venv`、`ensurepip`（embeddable 版标准行为） |
| 系统要求 | Windows 10/11 **x64**；ARM64 或 32 位需换成对应版本的 embeddable 包 |
| 无需 | 安装 Python、配 PATH、管理员权限、激活虚拟环境 |

**关于 tkinter**：标准库 `tkinter` 不在内置环境里，`import tkinter` 会失败。用 PyQt / PySide / wxPython / Flask / FastAPI 等第三方框架不受影响（pip 装自带二进制）。确实需要 tkinter 的话，要么改用系统 Python（见下表 `PY_LAUNCHER_USE_SYSTEM=1`），要么把完整版 Python 的 `Lib\tkinter\` + `_tkinter.pyd` + `tcl86t.dll`/`tk86t.dll` 补进便携目录。

**为什么可视化是网页而不是桌面窗口**：正因为内置环境没有 tkinter，做传统桌面 GUI 就得额外装几十 MB 的 PyQt 或补一堆 tcl/tk 的 dll，既破坏「零依赖」也容易在新电脑上缺运行库。控制台改用 Python 标准库 `http.server` + 系统自带浏览器，不新增任何依赖、断网可用、页面还能做出比原生小窗口更好看的卡片和实时日志。它只监听 `127.0.0.1`，不对外网开放，也没有任何后台常驻服务（关掉黑窗口就完全退出）。

**关于 venv**：内置环境不支持 `venv`，所以便携模式默认共享依赖、不建虚拟环境；需要严格隔离请用上面的 `.pydeps` 方案。切到系统 Python 时启动器仍会自动建 `.venv`（创建失败/超时会自动降级，不会卡死）。

内置 exe/dll 来自官方发布包并按标准方式配置 `_pth` 与 `site-packages`，未在 Windows 实机跑过；若启动时报错，把完整报错贴给我即可。

---

## 六、开关一览

| 环境变量 | 作用 |
|---|---|
| `PY_LAUNCHER_USE_SYSTEM=1` | 不用内置环境，改用系统 Python（会自动建 `.venv`） |
| `PY_LAUNCHER_PYTHON` | 指定 Python 解释器完整路径，优先级最高 |
| `PY_LAUNCHER_ISOLATE=1` | 每个项目独立依赖 `.pydeps\` |
| `PY_LAUNCHER_OFFLINE=1` | 完全离线，只用 `offline-wheels\` |
| `PY_LAUNCHER_INDEX` | pip 镜像源地址 |
| `PY_LAUNCHER_FORCE_INSTALL=1` | 每次都重新 `pip install -r` |
| `PY_LAUNCHER_NO_VENV=1` | 系统 Python 模式下不建虚拟环境 |
| `PY_LAUNCHER_NO_BROWSER=1` | 开控制台但不自动打开浏览器（自己访问日志里打印的地址） |
| `PY_LAUNCHER_USE_SYSTEM=1` | bat 层面直接改用系统 Python |

**可视化页面的开关**（在「⚙️ 运行设置」里，改完自动保存到 `.state\ui_settings.json`）：独立依赖、完全离线、每次强制重装、pip 镜像源、附加参数。前三个分别等价于 `PY_LAUNCHER_ISOLATE` / `PY_LAUNCHER_OFFLINE` / `PY_LAUNCHER_FORCE_INSTALL`；镜像源和附加参数是**全局**的，会应用到之后启动的每个项目，不用时记得清空。

命令行：
```bat
:: 用内置环境跑指定项目
拖到这里运行.bat D:\code\myproject

:: 指定入口 + 透传参数给程序
python-portable\python.exe py_launcher.py 我的项目 --entry src\main.py -- --port 8080

:: 隔离 + 离线 + 强制重装
python-portable\python.exe py_launcher.py 我的项目 --isolate --offline --force-install

:: 手动打开可视化控制台（双击 bat 已自动做这件事）
python-portable\python.exe py_launcher.py --ui
:: 强制命令行模式
拖到这里运行.bat --cli
```
`--` 之后的参数会原样传给你的程序（在 `sys.argv` 里）。双击 bat 无参数即 `--ui`；带参数（拖拽或手工传参）即命令行模式。

---

## 七、维护

**升级 pip**：`python-portable\python.exe -m pip install --upgrade pip`

**换 Python 3.11 补丁版本**：去镜像下载对应版本的 `python-3.11.x-embed-amd64.zip`，覆盖 `python-portable\` 里的 exe/dll/zip 等文件，**保留** `Lib\site-packages\`、`offline-wheels\`、`.py_launcher_state\`，并把新包的 `python311._pth` 改成：
```
python311.zip
.
Lib\site-packages

import site
```
换到 3.12 等大版本时，`_pth` 文件名和 `python3XX.zip` 会变，需同步处理。

**清空依赖状态**：删掉 `python-portable\.py_launcher_state\`（共享模式）或项目的 `.pydeps\`（隔离模式），下次启动会重装。

**重装全部依赖**：删掉 `python-portable\Lib\site-packages\` 里除 pip/setuptools/wheel 之外的包，或直接设 `PY_LAUNCHER_FORCE_INSTALL=1`。

---

## 八、常见问题

**Q：双击 bat 报「可视化模块加载失败：`No module named 'web_ui'`」？**
按下面两步查，九成是第一步：

1. **文件没解压到正确层级（最常见）**。看 bat 所在的那个文件夹里，是否同时有 `py_launcher.py`、`web_ui.py`、`web_ui.html`。补丁 zip 里的文件是**平铺**的，解压目标必须选**最里面那层 `PY启动器\`**（也就是 bat 所在的目录），不是外面那层 `PY启动器_便携版\`。选错层级时，文件会落到外面，里面还是旧文件 → 就会报这个错。PowerShell 里可这样确认：
   ```powershell
   dir D:\Desktop\PY启动器_便携版\PY启动器\web_ui.py
   dir D:\Desktop\PY启动器_便携版\PY启动器\web_ui.html
   ```
   看不到文件就把补丁重新解压到该目录覆盖。
2. **文件都在，但用了旧版 `py_launcher.py`**。原因和之前 `backend` 找不到是同一个：内置 embeddable Python 用 `python311._pth` 决定 `sys.path`，里面只有 `python-portable\` 下的目录，**既不含启动器根目录，也不会把正在运行的脚本所在目录加进来**，所以旧代码的 `import web_ui` 必然失败；系统 Python 没这毛病，本地测试才没暴露。

本版已双保险修好：bat 无参数时**直接运行 `web_ui.py`**（它启动时会自己把启动器根目录插进 `sys.path`）；`py_launcher.py --ui` 也改成按绝对路径加载 `web_ui.py`，两条路都不再依赖环境搜索路径。覆盖补丁后重新双击即可。命令行也可以直接开控制台：`python-portable\python.exe web_ui.py`。若仍报「可视化文件不全」，按报错里打印的完整路径把 `web_ui.py` / `web_ui.html` 放进去。

**Q：Gradio 程序报 `Exception in ASGI application`、`get_logger() takes 1 positional argument`、`startup-events failed (code 500)`、`Couldn't start the app`？**
**这不是网络或代理问题**（Gradio 那句 "Check your network or proxy settings" 是误导），是**依赖版本打架**，常见于 Gradio 6.x + FastAPI 0.165.x：

- FastAPI 0.165.x 的遥测代码按老写法调用 `_logs.get_logger("fastapi", 版本, provider, schema_url=...)`（3 个位置参数）；
- `opentelemetry-api` 从 **1.46.0** 起把 `get_logger` 改成了 `get_logger(name, *, version=...)`，**只收 1 个位置参数**；
- FastAPI 只声明了 `opentelemetry-api>=1.44.0` 却没设上限，pip 就装了最新的 1.46.0 → 每个请求都 500 → Gradio 自检端点失败 → 启动中止。

**最省事**：日志里出现这类报错时，日志栏会自动亮出 **🩹 一键修复**。点它会自动在项目的 `requirements.txt` 加上 `opentelemetry-api<1.46.0`（原文件备份成 `requirements.txt.bak`），并清掉旧依赖，然后重新点「▶ 运行」即可。

**手动做法**：点卡片上的「📝 清单」，在 `requirements.txt` 末尾加一行：
```
opentelemetry-api<1.46.0
```
保存 → 点「🧹 清理」 → 再点「▶ 运行」。实测 `opentelemetry-api 1.45.3` 与 FastAPI 0.165.1 兼容；工具包的 `offline-wheels\` 里内置了 1.45.3 及其依赖 `typing-extensions` 的 wheel，**隔离模式下断网也能满足这条约束**（项目其余依赖仍需联网或自行放 wheel）。

两点补充：
- 安装时若看到 `opentelemetry-sdk x.x requires opentelemetry-api==x.x, but you have 1.45.3 which is incompatible` 这类 pip 提示，说的是**共享环境里旧包**和本项目的独立依赖对不上；隔离模式下 `.pydeps\` 优先加载，不影响运行，不用管。
- 旧版在这类报错的日志末尾会误插一句「💡 找不到模块」，那是启动器自己打印的提示文字被误当成报错了；本版已修，只会给出上面这条版本冲突提示。

注意：`GRADIO_ANALYTICS_ENABLED=False` 关的是 Gradio 自己的统计，管不到 FastAPI 的 telemetry，别在这上面浪费时间。

顺带一提，日志里 `The parameters have been moved from the Blocks constructor to the launch() method in Gradio 6.0: css` 只是**警告**，不影响启动；哪天升级后真报错，把 `gr.Blocks(css=CSS)` 改成 `demo.launch(css=CSS)` 即可。

**Q：双击 bat 后弹出一个黑色窗口，然后开了浏览器？**
这是正常的：黑色窗口是本地控制台服务，浏览器里才是操作界面。**不要关掉黑窗口**，关了服务就停了；用完点页面右上角「退出控制台」，黑窗口会自己关闭。命令行模式（拖拽文件到 bat）时黑窗口结尾有 `pause`，会等你按键才关。

**Q：浏览器没自动弹出来？**
看黑窗口里打印的 `本机地址`（一般是 `http://127.0.0.1:18765/`），手动复制到浏览器打开即可。端口被占用时会自动顺延到下一个，以窗口里显示的地址为准。设 `PY_LAUNCHER_NO_BROWSER=1` 可禁止自动打开。

**Q：页面打开了但项目列表是空的？**
把 Python 项目文件夹**整个**放进启动器目录（或 `apps\`），再点页面右上角「刷新列表」。也可以点「打开启动器文件夹」直接跳过去拖文件夹；项目在别处不想拷，就点「➕ 选择文件夹」选中它（或左下方「或粘贴路径」填绝对路径），会作为「外部添加」出现在卡片里，点卡片上的「移除」可从列表去掉。

**Q：不小心双击了两次 bat，会开出好几个窗口吗？**
不会。控制台会把当前端口记在 `.state\ui.port`，第二次双击检测到已有实例后只把浏览器切到那个页面，不再起新服务。端口被占用时会自动顺延，以黑窗口里打印的地址为准。

**Q：程序运行时要我敲键盘输入（`input()`）怎么办？**
改用**把项目文件夹拖到 bat 图标上**的命令行方式。可视化页面里的日志是只读回显，没法往里打字，交互式脚本在页面里会直接读到 EOF。需要参数的话，用页面上的「附加参数」一次传完，或走命令行 `-- --port 8080`。

**Q：想同时跑好几个项目？**
可以，每个项目各自点「运行」，日志区上方的下拉框可切换查看不同任务的日志；卡片上会显示「● 运行中」，点「⏹ 停止」结束对应任务。「停止」会连子进程一起结束，不会留下残留进程。

**Q：退出控制台会关掉正在跑的程序吗？**
会。点「退出控制台」或直接关掉黑窗口时，所有仍在运行的任务都会被停止。

**Q：提示「没有可用的 Python」？**
说明 `python-portable\python.exe` 不在了。重新解压本工具包即可，或装系统 Python 3.8+ 兜底。

**Q：提示「当前 Python 里没有 pip」？**
内置环境的 `python-portable\Lib\site-packages\` 被删了。重新解压工具包即可。

**Q：报 `No module named 'xxx'`？**
把对应包写进项目根目录的 `requirements.txt`（注意 import 名和 pip 名可能不同：`PIL` → `Pillow`、`cv2` → `opencv-python`），下次启动自动装。改过清单会触发重装，没改过想强制重装用 `--force-install`。

**Q：报 `ModuleNotFoundError: No module named 'backend'`（或别的项目内部模块）？**
这不是缺第三方包，而是**入口脚本的目录没进 `sys.path`**。Windows embeddable Python 用 `python311._pth` 决定路径，会忽略 `PYTHONPATH`、也不把脚本所在目录加进去，所以 `gui.py` 里 `from backend.config import ...` 找不到同级的 `backend\` 文件夹。

启动器已通过 `python-portable\Lib\site-packages\sitecustomize.py` 修补：它读取启动器注入的 `PY_LAUNCHER_PROJECT` / `PY_LAUNCHER_DEPS`，把项目根目录（和隔离模式的 `.pydeps\`）插到 `sys.path` 最前面，效果与标准 Python 一致，且子进程同样生效。**该文件不能删**。日志里出现「模块搜索路径：项目根目录 …」即表示已生效。

若仍报错，请确认：`backend\` 与 `gui.py` 在同一层、项目文件夹是整体放进来的（没有少拷一层）；命令行可加 `--entry gui.py` 明确入口。

**Q：bat 里中文变成乱码，还报「'xxx' 不是内部或外部命令」？**
中文 Windows 的 cmd 会按 GBK 解析无 BOM 的 UTF-8 批处理文件，中文字节可能被拆成 `|`、`&` 这类命令分隔符，于是 `echo` 行被当成命令执行。本版 bat **全部改成纯 ASCII**，中文提示改由 `py_launcher.py` 输出（配合 `chcp 65001` 显示正常）。若你手里的还是旧 bat，请换成新版；自己改 bat 时也建议只写英文。

**Q：项目没有 `requirements.txt`？**
直接跳过依赖步骤，照常运行。建议补一个，哪怕里面只有注释。

**Q：入口文件不在根目录（比如 `src\main.py`）？**
启动器会递归找 `.py`（自动跳过 `.venv`、`__pycache__`、`site-packages`、隐藏目录等，大目录直接剪枝不遍历）；可视化页面把找到的候选做成卡片上的**下拉框**，直接选就行，不用敲编号；命令行可用 `--entry src\main.py` 固定下来。

**Q：GUI / Web 常驻程序能跑吗？**
可以，程序不退出时卡片一直显示「● 运行中」，日志持续滚动；点「⏹ 停止」结束。Flask / FastAPI / PyQt / QFluentWidgets 都适合。

**Q：中文路径、中文输出乱码？**
bat 已切 UTF-8 代码页（`chcp 65001`）并设置 `PYTHONUTF8=1`，Python 侧的中文输出正常；bat 自身保持纯 ASCII（原因见上一条）。极老的 Windows 控制台可在窗口属性里换成新终端，或改用 Windows Terminal。

**Q：多个项目怎么选？**
双击 bat 打开可视化页面，所有项目变成卡片、各自带入口下拉框，点哪个跑哪个；也可以给常用项目复制一份 bat，用拖拽方式一键直达（拖拽仍走命令行，输入序号选择）。
