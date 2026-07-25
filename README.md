# CodexWindow Pet

CodexWindow Pet 是一个使用 Python 和 PyQt5 开发的轻量桌面宠物。它以透明、无边框、可置顶的小窗口运行，可以拖拽、奔跑、跳跃、落地、挥手、散步，并通过气泡文字和粒子效果回应用户。

仓库根目录保留了可直接运行的 Linux x86_64 单文件程序 `CodexWindowPet`。接收者解压项目后，无需安装 Python 依赖即可启动。

## 当前版本

- 默认窗口约为 `174 x 223` 像素，可通过滚轮缩放。
- 使用 `assets/sprites/actions/run-cycle-v4/` 中的 12 张完整角色帧播放跑步动画。
- 拖动速度会影响跑步强度，V4 跑步序列约以 `26-46 FPS` 播放。
- 向左移动时镜像整张角色帧，向右移动时使用原始朝向。
- 向上拖动触发腾空跳跃，向下拖动触发保留的叉腿落地动作，松手后保留短暂缓冲。
- 上下拖动使用持续姿态记忆：快速经过或短暂停顿时，跳跃和叉腿动作仍会保持到足够看清。
- 跳跃或叉腿蹲下期间只要检测到明确的左右拖动，就会立即打断姿态并从跑步首帧开始，不会蹲着横向滑动。
- 支持挥手、散步、摸头、跳跃、害羞、转圈、投喂、打盹和摇一摇。
- 导入角色会生成跑步序列以及挥手、睡觉、跳舞、摸头、好奇、害羞、旋转和投喂独立动作图。
- 跟随鼠标以约 16 毫秒间隔更新目标，并使用速度限制与短时轨迹预测。
- “始终显示在最前面”会周期性重新提升窗口层级，减少被其他窗口覆盖的情况。
- 内置“角色工坊”：支持 AI 图生图和快速本地生成两种模式，完成后立即切换角色。
- 生成过的角色会长期列在 `切换角色 -> 我的角色` 中，切回内置角色不会删除或隐藏用户素材包。
- 角色工坊可以永久删除当前自定义角色，内置角色和用户目录外的路径不会被误删。
- AI 图生图会基于同一 IP 生成真实挥手、打盹、跳舞、投喂等姿势，以及 16 帧左右脚交替跑步素材。
- 转圈使用 8 个真实观察方向扩展为 16 帧，能看到侧脸与背面，不再压扁正面图模拟纸片旋转。
- 常规互动动作使用 12 帧独立序列，转身使用 16 帧多视角序列，动作、台词和粒子效果一一对应。
- 一二是新安装和“恢复默认角色”使用的内置默认角色；小橘子、小奶牛和小小牛仍可通过右键菜单即时切换。
- 一二使用独立绘制的左跑 8 帧、右跑 8 帧和无重影八方向转圈素材，不依赖单向跑步镜像或纸片压缩。
- 经典比耶、腾空跳跃和叉腿落地素材独立保留，后续生成不会覆盖。
- 气泡、字体、圆角、内边距和尾巴会随桌宠尺寸自适应，并为角色头顶预留独立空间。
- `小橘子回来啦` 等 10 字以内短句优先保持单行显示，小窗口仅在必要时轻微缩小字号。
- 角色按图片的真实 Alpha 主体边界填充舞台，透明留白不会再让小奶牛显得偏小。
- 自动保存位置、缩放、透明度、置顶状态、跟随鼠标开关和当前角色素材包。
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
| 向下拖动 | 切换到经典叉腿落地姿态 |
| 松开左键 | 停止追随并短暂播放落地动作 |
| 左键双击 | 挥手 |
| 鼠标滚轮 | 放大或缩小桌宠 |
| 鼠标悬停 | 进入轻微探头的好奇状态 |
| 右键 | 打开动作与设置菜单 |
| 托盘图标单击 | 挥手 |
| 托盘图标右键 | 显示托盘菜单 |

右键菜单还提供小橘子/小奶牛/小小牛切换、比个耶、散步、跳跃、害羞、转圈、投喂、打盹、摇一摇、角色工坊、透明度、置顶、跟随鼠标和位置重置等功能。

`转圈圈` 依次播放正面、左右 3/4 侧面、左右正侧面和背面等 8 个真实观察方向。内置一二让每个真实视角稳定保持两帧，组成无叠化双影的 16 帧序列；运行时只增加轻微上下起伏和阴影纵深变化，不再旋转、压扁或降低整张角色图片的透明度。

## 从一张图片创建桌宠

### 在应用内创建

1. 右键桌宠并打开 `角色工坊`。
2. 选择 `AI 图生图创建角色...`。
3. 选择一张主体清晰的 PNG、JPG、JPEG、WEBP 或 BMP。
4. 首次使用时输入自己的 OpenAI API 密钥并确认生成。
5. 等待互动动作、跑步和八方向转身三张精灵表生成；进度窗口不会阻塞桌宠动画。
6. 桌宠显示“新角色就位”后，新形象和全部动作会立即生效。

AI 模式以导入图作为唯一身份参考，依次生成 `4 x 4` 互动动作精灵表、`4 x 4` 跑步精灵表和 `4 x 2` 八方向转身精灵表。16 个动作关键姿势明确包含待机、两段挥手、双手比耶、哈欠、睡觉、左右跳舞、好奇、害羞、投喂、摸头反馈、腾空跳跃、叉腿落地、落地收尾和庆祝。程序会自动切格、移除色键背景、消除绿色边缘，再将关键姿势扩展为常规互动 12 帧、跑步 16 帧和转身 16 帧。角色身份、服装、配色、配件和绘制风格会在提示词中重复锁定。

动作表写入前还会进行质量检查：16 格至少需要 12 个不同姿势，且比耶、跳跃、叉腿和落地不能与待机图近似相同。重复静态图不会再被当成成功结果；质量校验或接口响应失败时会清理未完成的角色目录，避免“我的角色”持续累积半成品。每个新角色包还会保存 `sources/reference.png`，用于后续重新生成动作时继续引用原始 IP。

联网请求遇到 DNS、代理、超时或 `[Errno 101] 网络不可达` 时会自动重试 3 次。仍无法连接时，角色工坊会启用已经生成好的本地动作版并立即切换，不再丢弃整个创建结果；密钥、额度和接口返回的 HTTP 错误仍会明确提示。通过 `角色工坊 -> 配置图生图服务...` 可以同时设置 API 密钥和兼容 OpenAI Images Edit 的接口地址。

API 密钥和接口地址保存在 `~/.config/codexwindow-pet/image-api.json`，权限为 `0600`，不会写入项目目录、Git 仓库或角色素材包。也可以通过 `OPENAI_API_KEY` 环境变量提供密钥；`CODEX_PET_IMAGE_MODEL` 可覆盖默认模型，`CODEX_PET_IMAGE_API_URL` 可覆盖应用内配置的兼容 Images Edit 服务地址。

不方便联网时，可选择 `快速本地创建角色...`。本地模式仍会抠出主体并生成完整文件结构和多帧目录，但只使用连续形变，无法像图生图一样可靠地产生新的手势和被遮挡肢体。

生成的角色保存在：

```text
~/.local/share/codexwindow-pet/pets/<角色名称>/
```

右键 `切换角色` 可以在一二、小橘子、小奶牛和小小牛之间切换；其下的 `我的角色` 子菜单会列出所有有效用户素材包。`角色工坊 -> 恢复默认角色` 会切回内置一二，不会删除已生成角色；`删除当前自定义角色...` 会二次确认并永久删除当前用户角色；选择 `打开角色素材目录` 可以查看和继续编辑生成结果。

删除功能只允许处理 `~/.local/share/codexwindow-pet/pets/` 下的直接子目录。内置角色、项目资源和用户角色目录之外的自定义路径不会被应用删除。

### 使用命令行创建

```bash
python3 scripts/create_pet_from_image.py /path/to/character.png
```

使用图生图模式：

```bash
export OPENAI_API_KEY="your-api-key"
python3 scripts/create_pet_from_image.py /path/to/character.png --ai
```

指定名称和输出目录：

```bash
python3 scripts/create_pet_from_image.py \
  /path/to/character.jpg \
  --name "My Pet" \
  --output-root ./generated-pets
```

如果图片已经包含希望保留的背景，可以增加 `--keep-background`。

### 图片建议与能力边界

- 角色主体应完整，尽量不要被图片边缘裁断。
- 纯色或变化较小的背景会优先使用边缘连通分割，深色轮廓内部与背景同色的白色角色区域会被完整保留。
- 草地、室内和照片等复杂背景才会使用 GrabCut 最大主体分割，避免纯白角色被按颜色误删。
- 半透明边缘会进行背景色反混合处理，减少白底图片在深色桌面上出现浅色光边。
- 已有透明背景的 PNG 会直接保留原透明通道。
- 推荐正面或轻微侧身、四肢轮廓清楚的图片。

本地模式无法推断被身体遮挡的另一只手脚，因此只适合作为快速预览和离线回退。正式角色推荐使用 AI 图生图模式；图像模型会先生成真实关键姿势，应用再将关键姿势整理成可循环播放的动作序列。

## 动画实现

主循环由 `QTimer` 以约 16 毫秒的间隔驱动，负责更新状态、位置、动画帧、眨眼、气泡和粒子。

拖拽时不会让窗口完全瞬移到鼠标位置，而是使用追赶系数平滑接近目标点：

- 拖拽追赶系数：`0.72`
- 跟随采用帧率无关的指数响应：响应值 `14.0`，速度限制约 `620-2600 px/s`
- 跟随目标刷新间隔：约 `16 ms`
- 跟随停止距离：约 `30 px`
- 跟随预测时间：约 `35 ms`，用于补偿高速移动时的输入延迟
- 散步追赶系数：`0.10`，每帧限制在 `1.7-3.4 px`，保证散步动作不会一闪而过
- 跑步播放速度：`26 + walk_intensity * 20 FPS`
- 当前 V4 序列：12 张透明 PNG 完整帧
- 上拖跳跃保持约 `0.72 s`，下拖叉腿姿态保持约 `0.82 s`，释放后仍保留动作收尾
- 窗口顶部限制按角色可见 Alpha 顶部计算，气泡和透明留白可移出屏幕，但角色本体仍保留安全边距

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
  "builtin_pet": "yier",
  "pet_pack": "/home/user/.local/share/codexwindow-pet/pets/my-pet",
  "style_version": 4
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
│   ├── image_to_image.py          # 图生图请求、身份提示词、重试与失败清理
│   ├── main.py                    # 窗口、交互、动画、绘制和托盘
│   └── pet_maker.py               # 单图背景清理与动作素材生成器
├── assets/
│   ├── icons/
│   │   ├── codexwindow-pet.png    # 当前生效图标
│   │   ├── codexwindow-pet-v1.png # 上一版图标
│   │   └── codexwindow-pet-v2.png # 新版图标备份
│   ├── pets/cow/                  # 内置小奶牛完整素材包
│   ├── pets/yier/                 # 内置默认角色一二及双向跑步、八方向转圈
│   ├── pets/xiaoxiaoniu/          # 内置小小牛完整素材包
│   └── sprites/
│       ├── cute-pet.png           # 小橘子角色图
│       ├── cute-pet-v1.png        # 保留的经典比耶原图
│       ├── legacy/                # 历史跳跃、落地和比耶原素材
│       └── actions/
│           ├── idle-v1.png
│           ├── run-v1.png
│           ├── jump-v1.png
│           ├── land-v1.png
│           ├── drop-v1.png        # 向下拖动时的叉腿动作
│           ├── victory-v1.png     # 右键“比个耶”动作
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
│   ├── create_pet_from_image.py   # 命令行角色工坊
│   ├── install_linux_app.py       # 安装应用入口与开机自启动
│   ├── start_pet.sh               # 可执行程序/源码兼容启动器
│   └── uninstall_linux_app.py     # 卸载桌面集成文件
├── examples/
│   └── cow/                       # 干净牛角色与 4 x 4 跑步动作表示例
└── tests/
    ├── test_animation_assets.py   # 动画帧完整性检查
    ├── test_config.py             # 配置读写与兼容性测试
    └── test_pet_maker.py          # 单图生成、透明背景与帧差异测试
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

- 默认角色：`assets/pets/yier/sprites/cute-pet.png`
- 小橘子角色：`assets/sprites/cute-pet.png`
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

气泡文字使用粗体，短文本为 `15px`，较长文本为 `14px`。气泡位置读取当前动作 PNG 的真实 Alpha 边界，因此小橘子、小奶牛和自定义角色会使用不同间距；尾尖与角色顶部始终保留小幅安全距离。

当前缩放范围为 `0.42-1.65`。放大时窗口、角色、气泡和字体同步缩放，小橘子不再受旧版 `1.2` 上限限制。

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
python3 -m py_compile codex_pet/main.py codex_pet/config.py codex_pet/pet_maker.py
python3 -m unittest discover -s tests -v
git diff --check
```

当前测试覆盖配置读写与迁移、V4 跑步素材、单图素材包生成、多帧动作目录、AI 精灵表切分、色键背景清理、画布尺寸和帧差异。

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

`build/`、`dist/`、`release/`、`output/`、`*.spec`、Linux 安装包和根目录的 `CodexWindowPet` 都属于构建产物，由 `.gitignore` 忽略。根目录程序仍会保留在本机文件夹中供直接分发；上传 GitHub 时建议把它作为 Release 附件发布，源码版本提交不再重复存储大型二进制文件。

## 上传 GitHub

仓库已经初始化 Git。首次提交可执行：

```bash
git status
git add .
git commit -m "Add CodexWindow desktop pet"
```

推送前建议先运行测试，并确认未加入本地日志、虚拟环境、构建缓存、`.env`、密钥文件或个人配置文件：

```bash
python3 -m unittest discover -s tests -v
git diff --check
git status --ignored
```

`.gitignore` 已覆盖 Python 缓存、虚拟环境、测试报告、IDE 文件、日志、临时文件、环境变量文件、证书密钥、PyInstaller 中间产物、安装包和本地生成目录。`assets/` 下正式纳入项目的内置角色与动作素材不会被忽略。

## 兼容性说明

- Linux X11 对透明、无边框和窗口置顶支持最稳定。
- Wayland 下的窗口置顶、全局位置和托盘行为取决于桌面合成器。
- 系统没有托盘区域时，桌宠仍可运行，但不会创建托盘图标。
- Windows 和 macOS 可以从源码运行，但需要在目标系统上重新测试并打包。

## License 与素材

发布到 GitHub 前请补充适合项目的 `LICENSE` 文件，并确认所有角色、图标和参考素材拥有可公开分发的授权。参考图片不应直接提交到仓库，除非你拥有明确的再分发权利。
