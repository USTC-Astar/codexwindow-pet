# CodexWindow Pet

CodexWindow Pet 是一个使用 Python 和 PyQt5 开发的轻量桌面宠物。它以透明、无边框、可置顶的小窗口运行，可以拖拽、奔跑、跳跃、落地、挥手、散步，并通过气泡文字和粒子效果回应用户。

仓库根目录保留了可直接运行的 Linux x86_64 单文件程序 `CodexWindowPet`。接收者解压项目后，无需安装 Python 依赖即可启动。

## 当前版本

- 默认窗口约为 `174 x 223` 像素，可通过滚轮缩放。
- 使用 `assets/sprites/actions/run-cycle-v4/` 中的 12 张完整角色帧播放跑步动画。
- 拖动速度会影响跑步强度，V4 跑步序列约以 `26-46 FPS` 播放。
- 向左移动时镜像整张角色帧，向右移动时使用原始朝向。
- 向上拖动触发跳跃，向下拖动触发落地，松手后保留短暂落地缓冲。
- 支持挥手、散步、摸头、跳跃、害羞、转圈、投喂、打盹和摇一摇。
- 支持跟随鼠标、窗口置顶、透明度调节和回到屏幕右下角。
- 气泡文字优先使用粗体楷体，气泡主体和三角尾巴由同一条路径绘制。
- 自动保存位置、缩放、透明度、置顶状态和跟随鼠标开关。
- 支持 Linux 应用菜单、桌面快捷方式和开机自启动。
- 保留 V1、V2 和当前生效图标，方便后续切换或替换。

## 直接运行

在 Linux x86_64 桌面环境中，可直接双击项目根目录的 `CodexWindowPet`，也可以在终端运行：

```bash
cd /home/zzs/codexwindow-pet
./CodexWindowPet
```

如果文件管理器询问“显示”还是“运行”，请选择运行。若文件失去可执行权限，可执行：

```bash
chmod +x CodexWindowPet
```

> 单文件程序在构建它的 Linux 环境及相近发行版上兼容性最好。Windows 和 macOS 需要在对应系统上重新打包。

## 安装为桌面应用

安装脚本会创建应用菜单入口、桌面快捷方式和开机自启动项：

```bash
python3 scripts/install_linux_app.py
```

安装位置：

| 内容 | 路径 |
| --- | --- |
| 应用菜单入口 | `~/.local/share/applications/codexwindow-pet.desktop` |
| 开机自启动项 | `~/.config/autostart/codexwindow-pet.desktop` |
| 桌面快捷方式 | `~/桌面/CodexWindow Pet.desktop` 或 `~/Desktop/CodexWindow Pet.desktop` |
| 已安装图标 | `~/.local/share/icons/codexwindow-pet.png` |

卸载上述桌面集成文件：

```bash
python3 scripts/uninstall_linux_app.py
```

卸载脚本只删除快捷方式、自启动项和已安装图标，不会删除项目文件与用户配置。

## 交互方式

| 操作 | 效果 |
| --- | --- |
| 左键轻点 | 摸摸头并显示爱心粒子 |
| 左键拖动 | 桌宠追随鼠标位置并播放连续跑步动画 |
| 向上拖动 | 切换到腾空跳跃姿态 |
| 向下拖动 | 切换到落地缓冲姿态 |
| 松开左键 | 停止追随并短暂播放落地动作 |
| 左键双击 | 挥手 |
| 鼠标滚轮 | 放大或缩小桌宠 |
| 鼠标悬停 | 进入轻微探头的好奇状态 |
| 右键 | 打开动作与设置菜单 |
| 托盘图标单击 | 挥手 |
| 托盘图标右键 | 显示托盘菜单 |

右键菜单还提供散步、跳跃、害羞、转圈、投喂、打盹、摇一摇、透明度、置顶、跟随鼠标和位置重置等功能。

## 动画实现

主循环由 `QTimer` 以约 16 毫秒的间隔驱动，负责更新状态、位置、动画帧、眨眼、气泡和粒子。

拖拽时不会让窗口完全瞬移到鼠标位置，而是使用追赶系数平滑接近目标点：

- 拖拽追赶系数：`0.72`
- 自动散步追赶系数：`0.36`
- 跑步播放速度：`26 + walk_intensity * 20 FPS`
- 当前 V4 序列：12 张透明 PNG 完整帧

`walk_intensity` 综合目标距离和拖拽速度计算，取值范围为 `0.0-1.0`。它同时影响播放帧率、身体起伏和尘埃粒子的出现频率。

## 用户配置

运行状态保存在：

```text
~/.codexwindow-pet.json
```

配置示例：

```json
{
  "x": 1200,
  "y": 680,
  "scale": 0.62,
  "opacity": 0.98,
  "always_on_top": true,
  "follow_cursor": false,
  "style_version": 3
}
```

配置损坏或字段无效时，程序会回退到默认值。删除该文件可以恢复默认配置。

## 从源码运行

### Linux

```bash
cd codexwindow-pet
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python run_pet.py
```

### Windows PowerShell

```powershell
cd codexwindow-pet
py -3 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python run_pet.py
```

运行环境要求和验收标准见 [REQUIREMENTS.md](REQUIREMENTS.md)。

## 项目结构

```text
codexwindow-pet/
├── CodexWindowPet                 # Linux x86_64 单文件可执行程序
├── run_pet.py                     # 源码启动入口
├── requirements.txt               # Python 运行依赖
├── README.md                      # 使用与开发说明
├── REQUIREMENTS.md                # 功能、兼容性和验收要求
├── codex_pet/
│   ├── __init__.py
│   ├── config.py                  # 配置读取、校验、迁移与保存
│   └── main.py                    # 窗口、交互、动画、绘制和托盘
├── assets/
│   ├── icons/
│   │   ├── codexwindow-pet.png    # 当前生效图标
│   │   ├── codexwindow-pet-v1.png # 上一版图标
│   │   └── codexwindow-pet-v2.png # 新版图标备份
│   └── sprites/
│       ├── cute-pet.png           # 默认角色图
│       └── actions/
│           ├── idle-v1.png
│           ├── run-v1.png
│           ├── jump-v1.png
│           ├── land-v1.png
│           ├── run-cycle-v4/      # 当前使用的 12 帧跑步序列
│           │   ├── run-01.png
│           │   ├── ...
│           │   └── run-12.png
│           ├── run-cycle-v5/      # 历史实验素材，运行时不加载
│           ├── run-cycle-v6/
│           ├── run-cycle-v7/
│           ├── run-cycle-v8/
│           └── run-cycle-v9/
├── scripts/
│   ├── install_linux_app.py       # 安装应用入口与开机自启动
│   ├── start_pet.sh               # 可执行程序/源码兼容启动器
│   └── uninstall_linux_app.py     # 卸载桌面集成文件
└── tests/
    ├── test_animation_assets.py   # 动画帧完整性检查
    └── test_config.py             # 配置读写与兼容性测试
```

## 修改桌宠

### 修改台词

编辑 `codex_pet/main.py` 中的 `MESSAGES`：

```python
MESSAGES = [
    "开工",
    "我在",
    "休息一下",
]
```

### 修改尺寸

编辑 `codex_pet/config.py`：

- `DEFAULT_SCALE`：默认缩放比例。
- `MIN_SCALE`：允许的最小缩放比例。
- `MAX_SCALE`：允许的最大缩放比例。

修改默认值后，如果旧配置仍在生效，请删除 `~/.codexwindow-pet.json` 再启动。

### 替换角色与动作

- 默认角色：`assets/sprites/cute-pet.png`
- 待机动作：`assets/sprites/actions/idle-v1.png`
- 跳跃动作：`assets/sprites/actions/jump-v1.png`
- 落地动作：`assets/sprites/actions/land-v1.png`
- 跑步动画：`assets/sprites/actions/run-cycle-v4/run-01.png` 到 `run-12.png`

跑步帧建议满足以下条件：

1. 所有图片使用相同尺寸的透明 RGBA 画布。
2. 角色脚底基线、身体中心和整体比例保持一致。
3. 每一帧都是完整角色，不把腿作为独立贴图临时拼接。
4. 左脚在前和右脚在前的阶段都必须存在。
5. 文件名使用两位数字，确保字典序就是播放顺序。

### 修改对话字体

程序按以下顺序寻找可用楷体：

1. `KaiTi`
2. `STKaiti`
3. `AR PL UKai CN`
4. `FZKai-Z03`
5. `Noto Serif CJK SC`
6. 系统 `serif` 兜底字体

气泡文字使用粗体，短文本为 `15px`，较长文本为 `14px`。

## 更换图标

图标文件说明：

- `assets/icons/codexwindow-pet.png`：当前生效图标。
- `assets/icons/codexwindow-pet-v1.png`：保留的上一版图标。
- `assets/icons/codexwindow-pet-v2.png`：新版图标备份。

切换到 V1 图标并刷新桌面入口：

```bash
python3 scripts/install_linux_app.py --icon assets/icons/codexwindow-pet-v1.png
```

切换到 V2 图标：

```bash
python3 scripts/install_linux_app.py --icon assets/icons/codexwindow-pet-v2.png
```

使用自定义图标：

```bash
python3 scripts/install_linux_app.py --icon /path/to/my-icon.png
```

推荐使用 `512 x 512`、透明背景的 PNG。安装脚本会：

1. 将指定图片复制为 `assets/icons/codexwindow-pet.png`。
2. 将当前图标安装到 `~/.local/share/icons/codexwindow-pet.png`。
3. 重写应用菜单、桌面快捷方式和开机自启动文件。

如果桌面没有立即刷新图标，请重新打开文件管理器或注销后重新登录。

## 测试

```bash
python3 -m py_compile codex_pet/main.py codex_pet/config.py
python3 -m unittest discover -s tests -v
git diff --check
```

当前测试覆盖配置默认值、异常配置回退、旧版本配置迁移、配置读写，以及 V4 跑步帧数量与图片完整性。

## 打包

安装 PyInstaller：

```bash
python -m pip install pyinstaller
```

在项目根目录构建：

```bash
pyinstaller \
  --noconsole \
  --onefile \
  --name CodexWindowPet \
  --add-data assets:assets \
  run_pet.py
```

将构建结果放到项目根目录：

```bash
install -m 755 dist/CodexWindowPet ./CodexWindowPet
```

`build/`、`dist/` 和 `*.spec` 是构建产物，已由 `.gitignore` 忽略。根目录的 `CodexWindowPet` 是有意保留并用于分发的成品程序。

## 上传 GitHub

仓库已经初始化 Git。首次提交可执行：

```bash
git status
git add .
git commit -m "Add CodexWindow desktop pet"
```

推送前建议先运行测试，并确认未加入本地日志、虚拟环境、构建缓存或个人配置文件。

## 兼容性说明

- Linux X11 对透明、无边框和窗口置顶支持最稳定。
- Wayland 下的窗口置顶、全局位置和托盘行为取决于桌面合成器。
- 系统没有托盘区域时，桌宠仍可运行，但不会创建托盘图标。
- Windows 和 macOS 可以从源码运行，但需要在目标系统上重新测试并打包。

## License 与素材

发布到 GitHub 前请补充适合项目的 `LICENSE` 文件，并确认所有角色、图标和参考素材拥有可公开分发的授权。参考图片不应直接提交到仓库，除非你拥有明确的再分发权利。
