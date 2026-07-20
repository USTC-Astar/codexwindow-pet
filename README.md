# CodexWindow Pet

一个参考 CodexWindow 桌面版体验的轻量桌宠。窗口透明、无边框、默认置顶，可以拖拽移动；造型参考你给的黄色橘色软萌角色，使用透明 PNG 精灵图作为本体，Qt 负责桌面窗口、托盘和交互。

## Features

- 小尺寸透明置顶桌宠窗口，默认约 `174 x 223` 像素。
- 左键拖拽时桌宠会用走路动画跟随鼠标，滚轮缩放。
- 单击摸摸头，双击挥手，右键打开动作菜单。
- 支持挥手、散步、摸头、跳一下、贴贴害羞、转圈圈、喂点心、打盹、摇一摇。
- 支持跟随鼠标、透明度、置顶开关、回到右下角。
- 动作带小爱心、星星、泡泡、点心和走路尘埃粒子反馈。
- 系统托盘图标，支持显示/隐藏和退出。
- 自动保存位置、缩放、透明度和置顶状态到 `~/.codexwindow-pet.json`。
- Linux 下支持安装为桌面应用、桌面快捷方式和开机自启动。
- 保留新版和上一版图标预设，后续可以一键切换或替换自定义图标。

## Direct Launch

项目根目录已经包含 Linux 单文件可执行程序：

```bash
./CodexWindowPet
```

如果要把项目文件夹发给别人，同为 Linux x86_64 桌面环境时，对方解压后直接双击根目录的 `CodexWindowPet` 即可启动桌宠；不需要先安装 Python 依赖。不同发行版的文件管理器可能会询问“运行”或“执行”，选择运行即可。

## Quick Start

```bash
cd codexwindow-pet
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python run_pet.py
```

## Install As App

Linux 桌面环境下执行：

```bash
cd codexwindow-pet
python3 scripts/install_linux_app.py
```

安装后会创建：

- 应用启动器：`~/.local/share/applications/codexwindow-pet.desktop`
- 开机自启动：`~/.config/autostart/codexwindow-pet.desktop`
- 桌面快捷方式：`~/桌面/CodexWindow Pet.desktop` 或 `~/Desktop/CodexWindow Pet.desktop`
- 应用图标：`~/.local/share/icons/codexwindow-pet.png`

使用上一版图标安装：

```bash
python3 scripts/install_linux_app.py --icon assets/icons/codexwindow-pet-v1.png
```

卸载桌面入口：

```bash
python3 scripts/uninstall_linux_app.py
```

Windows PowerShell:

```powershell
cd codexwindow-pet
py -3 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python run_pet.py
```

## Controls

- 左键拖动：移动桌宠。
- 拖动时：桌宠会朝鼠标方向走过去。
- 左键轻点：摸摸头，冒小爱心。
- 鼠标滚轮：放大或缩小。
- 左键双击：挥手。
- 鼠标悬停：桌宠会轻微探头。
- 右键：打开菜单，可以触发散步、挥手、跳跃、害羞、转圈、喂点心、睡觉、摇一摇。
- 右键菜单 `跟随鼠标`：开启后桌宠会在距离较远时主动走向鼠标。
- 托盘图标：单击挥手，右键打开托盘菜单。

## Project Structure

```text
codexwindow-pet/
├── codex_pet/
│   ├── __init__.py
│   ├── config.py
│   └── main.py
├── CodexWindowPet
├── assets/
│   ├── icons/
│   │   ├── README.md
│   │   ├── codexwindow-pet-v1.png
│   │   ├── codexwindow-pet-v2.png
│   │   └── codexwindow-pet.png
│   └── sprites/
│       └── cute-pet.png
├── scripts/
│   ├── install_linux_app.py
│   ├── start_pet.sh
│   └── uninstall_linux_app.py
├── tests/
│   └── test_config.py
├── run_pet.py
├── requirements.txt
├── REQUIREMENTS.md
├── README.md
└── .gitignore
```

## Customize

- 修改台词：编辑 `codex_pet/main.py` 里的 `MESSAGES`。
- 修改默认大小：编辑 `codex_pet/config.py` 里的 `DEFAULT_SCALE`。
- 修改大小范围：编辑 `codex_pet/config.py` 里的 `MIN_SCALE` 和 `MAX_SCALE`。
- 替换桌宠外观：替换 `assets/sprites/cute-pet.png`。建议使用透明 PNG，主体居中并保留少量边距。

## Change Icon

应用默认读取 `assets/icons/codexwindow-pet.png` 作为当前图标。项目里保留了两个预设：

- `assets/icons/codexwindow-pet-v1.png`：上一版图标。
- `assets/icons/codexwindow-pet-v2.png`：当前新版图标备份。

切换到上一版图标：

```bash
python3 scripts/install_linux_app.py --icon assets/icons/codexwindow-pet-v1.png
```

切回当前新版图标：

```bash
python3 scripts/install_linux_app.py --icon assets/icons/codexwindow-pet-v2.png
```

使用自己的图标：

```bash
python3 scripts/install_linux_app.py --icon /path/to/my-icon.png
```

建议自定义图标使用透明背景 PNG，推荐尺寸 `512 x 512`。脚本会把指定图片复制成 `assets/icons/codexwindow-pet.png`，再刷新应用菜单、桌面快捷方式和开机自启动使用的图标。文件管理器如果没有立刻刷新图标，重新打开文件管理器或注销后再登录即可。

## Test

```bash
python -m unittest discover -s tests
```

## Package

可选使用 PyInstaller 生成单文件程序：

```bash
python -m pip install pyinstaller
pyinstaller --noconsole --onefile --name CodexWindowPet --add-data assets:assets run_pet.py
cp dist/CodexWindowPet ./CodexWindowPet
chmod +x ./CodexWindowPet
```

根目录的 `CodexWindowPet` 是用于直接分发的启动程序；`build/`、`dist/` 和 `*.spec` 是构建中间产物，不会被 Git 跟踪。

## GitHub

首次上传仓库可以执行：

```bash
git init
git add .
git commit -m "Initial CodexWindow Pet"
```

参考图只作为风格参考，仓库不包含原图或第三方素材。
