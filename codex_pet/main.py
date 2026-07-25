"""CodexWindow Pet 的 Qt 主程序。

本模块负责透明桌面窗口、鼠标交互、动作状态、跑步序列、粒子效果、
气泡绘制和系统托盘。角色逻辑集中在 :class:`PetWindow` 中，便于从源码
运行和 PyInstaller 单文件程序共用同一套实现。
"""

from dataclasses import dataclass
import json
import math
import random
import shutil
import sys
import threading
import time
from pathlib import Path
from typing import List, Optional, Tuple

from PIL import Image
from PyQt5.QtCore import QObject, QPoint, QRectF, QTimer, Qt, QUrl, pyqtSignal
from PyQt5.QtGui import (
    QColor,
    QCursor,
    QDesktopServices,
    QFont,
    QFontDatabase,
    QFontMetrics,
    QIcon,
    QLinearGradient,
    QPainter,
    QPainterPath,
    QPen,
    QPixmap,
    QRadialGradient,
)
from PyQt5.QtWidgets import (
    QAction,
    QApplication,
    QFileDialog,
    QInputDialog,
    QLineEdit,
    QMenu,
    QMessageBox,
    QProgressDialog,
    QSystemTrayIcon,
    QWidget,
)

from .config import DEFAULT_CONFIG_PATH, MAX_SCALE, MIN_SCALE, PetConfig, load_config, save_config
from .image_to_image import (
    generate_ai_pet_pack,
    load_image_api_key,
    load_image_api_url,
    save_image_api_settings,
)
from .pet_maker import USER_PET_ROOT, generate_pet_pack


# 所有绘制都基于固定逻辑画布，窗口缩放时由 QPainter 统一映射。
BASE_WIDTH = 280
BASE_HEIGHT = 360

# 约 60 FPS 的主循环间隔。位置、动画和粒子都由同一个时钟推进。
FRAME_MS = 16

# 拖拽需要快速追手，跟随鼠标也要在短时间内到达目标。
DRAG_CATCHUP_FACTOR = 0.72
DRAG_MIN_STEP = 18.0
FOLLOW_RESPONSE = 14.0
FOLLOW_MIN_SPEED = 620.0
FOLLOW_MAX_SPEED = 2600.0
FOLLOW_UPDATE_SECONDS = 0.016
FOLLOW_STOP_DISTANCE = 30.0
FOLLOW_PREDICTION_SECONDS = 0.035
STROLL_CATCHUP_FACTOR = 0.10
STROLL_MIN_STEP = 1.7
STROLL_MAX_STEP = 3.4
TOPMOST_RAISE_SECONDS = 1.2

# 跳跃/落地姿态需要保留一段时间，避免只闪过一帧。
DRAG_JUMP_HOLD_SECONDS = 0.72
DRAG_LAND_HOLD_SECONDS = 0.82
RELEASE_JUMP_HOLD_SECONDS = 0.68
RELEASE_LAND_HOLD_SECONDS = 0.88

# 拖拽方向意图阈值。横向意图明确后应立即打断跳跃/蹲下保持并开始跑步。
DRAG_HORIZONTAL_SWITCH_PX = 4

# 空闲时随机显示的短句。
MESSAGES = [
    "开工",
    "我在",
    "休息一下",
    "先跑测试",
    "提交要清爽",
    "点我挥手",
]

# 按平台常见程度排列的中文楷体回退列表。
SPEECH_FONT_FAMILIES = (
    "KaiTi",
    "STKaiti",
    "AR PL UKai CN",
    "FZKai-Z03",
    "Noto Serif CJK SC",
)

ACTION_FPS = {
    "wave": 8.0,
    "sleep": 3.0,
    "dance": 9.0,
    "poke": 10.0,
    "curious": 5.0,
    "shy": 5.0,
    "spin": 12.0,
    "feed": 7.0,
}
NON_LOOPING_ACTIONS = {"sleep", "poke", "curious", "shy"}

# 内置角色元数据集中维护，切换菜单、资源目录和欢迎语使用同一份配置。
BUILTIN_PETS = {
    "yier": ("一二", "yier", "一二回来啦"),
    "xiaojuzi": ("小橘子", None, "小橘子回来啦"),
    "cow": ("小奶牛", "cow", "小奶牛来啦"),
    "xiaoxiaoniu": ("小小牛", "xiaoxiaoniu", "小小牛来啦"),
}


def drag_motion_intent(delta: QPoint) -> str:
    """根据单次鼠标位移判断跳跃、下落、跑步或继续保持当前姿态。"""

    horizontal = abs(delta.x())
    vertical = abs(delta.y())
    if horizontal >= DRAG_HORIZONTAL_SWITCH_PX and horizontal >= vertical * 1.25:
        return "run"
    if delta.y() < -4 and vertical > horizontal * 0.38:
        return "jump"
    if delta.y() > 5 and vertical > horizontal * 0.38:
        return "drop"
    return "hold"


class PetImportBridge(QObject):
    """把后台角色生成结果安全转回 Qt 主线程。"""

    progress = pyqtSignal(int, str)
    finished = pyqtSignal(object)
    failed = pyqtSignal(str)


@dataclass
class Particle:
    """单个粒子的运行时数据，坐标使用 280 x 360 逻辑画布。"""

    kind: str
    x: float
    y: float
    vx: float
    vy: float
    life: float
    ttl: float
    size: float
    color: Tuple[int, int, int]


class PetWindow(QWidget):
    """透明桌宠主窗口，维护状态并响应 Qt 的绘制与输入事件。"""

    def __init__(self, config_path: Path = DEFAULT_CONFIG_PATH):
        super().__init__()
        self.config_path = config_path
        self.config = load_config(config_path)

        # 通用动作状态：idle、wave、sleep、dance、jump 等共用持续时间。
        self.frame = 0
        self.mode = "idle"
        self.mode_started_at = time.monotonic()
        self.mode_until = 0.0
        self.message = ""
        self.message_until = 0.0
        self.next_thought_at = time.monotonic() + random.uniform(7.0, 14.0)
        self.blink_frames = 0
        self.next_blink_frame = random.randint(80, 170)

        # 鼠标拖拽状态。drag_started 用于区分轻点和真正的拖动。
        self.drag_offset = QPoint()
        self.dragging = False
        self.drag_started = False
        self.press_global_pos = QPoint()

        # 位移与跑步状态。窗口逐帧追赶 walk_target_pos，避免生硬瞬移。
        self.walk_target_pos = None
        self.walk_motion_kind = "idle"
        self.walk_direction = 1
        self.walk_intensity = 0.0
        self.walk_phase = 0.0
        self.run_frame_position = 0.0
        self.last_tick_at = time.monotonic()
        self.motion_pose = "idle"
        self.motion_pose_until = 0.0
        self.last_drag_vertical_pose = ""
        self.last_drag_vertical_at = 0.0
        self.drag_speed = 0.0
        self.last_drag_global_pos = QPoint()
        self.last_drag_event_at = 0.0

        # 自动跟随、粒子、图片资源和字体均在窗口创建时准备好。
        self.follow_cursor_enabled = self.config.follow_cursor
        self.last_follow_update = 0.0
        self.last_cursor_pos = QCursor.pos()
        self.last_cursor_sample_at = time.monotonic()
        self.follow_velocity_x = 0.0
        self.follow_velocity_y = 0.0
        self.last_raise_at = 0.0
        self.particles: List[Particle] = []
        self.pixmap_alpha_bounds = {}
        self.visible_pet_top_logical = self._sprite_stage_top() + 8.0
        self.current_pet_offset_y = 8.0
        self.sprite_pixmap = self._load_sprite()
        self.action_pixmaps = self._load_action_sprites()
        self.action_sequences = self._load_action_sequences()
        self.run_frames = self._load_run_frames()
        self.directional_run_frames = self._load_directional_run_frames()
        self.speech_font_family = self._resolve_speech_font_family()
        self.next_action_at = time.monotonic() + random.uniform(10.0, 18.0)
        self.import_bridge = None
        self.import_progress = None
        self.import_thread = None

        self.setWindowTitle("CodexWindow Pet")
        self.setMouseTracking(True)
        self.setWindowOpacity(self.config.opacity)
        self.setAttribute(Qt.WA_TranslucentBackground, True)
        self._apply_window_flags(show_after=False)
        self._resize_to_scale()
        self._restore_position()

        # Qt 定时器是整个动画系统的心跳。
        self.timer = QTimer(self)
        self.timer.timeout.connect(self._tick)
        self.timer.start(FRAME_MS)

    def _apply_window_flags(self, show_after: bool = True) -> None:
        """应用透明工具窗口需要的标志，并按配置决定是否置顶。"""

        flags = Qt.FramelessWindowHint | Qt.Tool
        if self.config.always_on_top:
            flags |= Qt.WindowStaysOnTopHint
        self.setWindowFlags(flags)
        if show_after:
            self.show()
            if self.config.always_on_top:
                self.raise_()

    def _resize_to_scale(self) -> None:
        """限制缩放范围，再由基础画布计算窗口的真实像素尺寸。"""

        self.config.scale = max(MIN_SCALE, min(MAX_SCALE, self.config.scale))
        self.setFixedSize(
            int(BASE_WIDTH * self.config.scale),
            int(BASE_HEIGHT * self.config.scale),
        )

    def _window_scale(self) -> float:
        """返回窗口相对 280 像素基础宽度的实际缩放比例。"""

        return max(0.01, self.width() / BASE_WIDTH)

    def _sprite_stage_top(self) -> float:
        """为气泡预留头顶空间，大尺寸时同步增加角色顶部留白。"""

        window_scale = self._window_scale()
        return max(58.0, 47.0 / window_scale)

    @staticmethod
    def _bundled_asset_root() -> Path:
        """返回程序自带资源目录，同时兼容源码和 PyInstaller。"""

        if getattr(sys, "frozen", False) and hasattr(sys, "_MEIPASS"):
            return Path(sys._MEIPASS) / "assets"
        return Path(__file__).resolve().parent.parent / "assets"

    def _asset_root(self) -> Path:
        """优先返回用户角色素材包，无效时安全回退到内置资源。"""

        if self.config.pet_pack:
            pack_root = Path(self.config.pet_pack).expanduser()
            if self._is_valid_pet_pack(pack_root):
                return pack_root
        bundled_root = self._bundled_asset_root()
        _label, bundled_folder, _message = BUILTIN_PETS.get(
            self.config.builtin_pet,
            BUILTIN_PETS["yier"],
        )
        if bundled_folder:
            pet_root = bundled_root / "pets" / bundled_folder
            if self._is_valid_pet_pack(pet_root):
                return pet_root
        return bundled_root

    def _load_pixmap(self, path: Path) -> QPixmap:
        """加载图片并缓存真实透明边界，供气泡和裁切逻辑复用。"""

        pixmap = QPixmap(str(path))
        if pixmap.isNull():
            return pixmap
        try:
            with Image.open(path) as image:
                alpha_bbox = image.convert("RGBA").getchannel("A").getbbox()
        except (OSError, ValueError):
            alpha_bbox = None
        if alpha_bbox:
            left, top, right, bottom = alpha_bbox
            self.pixmap_alpha_bounds[int(pixmap.cacheKey())] = QRectF(
                left,
                top,
                right - left,
                bottom - top,
            )
        return pixmap

    @staticmethod
    def _is_valid_pet_pack(pack_root: Path) -> bool:
        """确认素材包拥有角色图、单帧动作和至少 12 张跑步帧。"""

        sprite_root = pack_root / "sprites"
        action_root = sprite_root / "actions"
        required = (
            sprite_root / "cute-pet.png",
            action_root / "idle-v1.png",
            action_root / "jump-v1.png",
            action_root / "land-v1.png",
        )
        if not all(path.is_file() and path.stat().st_size > 0 for path in required):
            return False
        run_root = action_root / "run-cycle-v4"
        expected = [run_root / f"run-{index:02d}.png" for index in range(1, 13)]
        return all(path.is_file() and path.stat().st_size > 0 for path in expected)

    def _load_sprite(self) -> QPixmap:
        sprite_path = self._asset_root() / "sprites" / "cute-pet.png"
        pixmap = self._load_pixmap(sprite_path)
        return pixmap if not pixmap.isNull() else QPixmap()

    def _load_action_sprites(self) -> dict:
        """加载单帧动作；缺失资源会在绘制时回退到默认角色图。"""

        action_root = self._asset_root() / "sprites" / "actions"
        pixmaps = {}
        for name in (
            "idle",
            "run",
            "jump",
            "land",
            "drop",
            "victory",
            "wave",
            "sleep",
            "dance",
            "poke",
            "curious",
            "shy",
            "spin",
            "feed",
        ):
            pixmap = self._load_pixmap(action_root / f"{name}-v1.png")
            if not pixmap.isNull():
                pixmaps[name] = pixmap
        return pixmaps

    def _load_action_sequences(self) -> dict:
        """加载每种互动的多帧序列；旧素材包没有目录时仍可用单帧回退。"""

        action_root = self._asset_root() / "sprites" / "actions"
        sequences = {}
        for action in ACTION_FPS:
            frames = []
            for path in sorted((action_root / f"{action}-cycle").glob("frame-*.png")):
                pixmap = self._load_pixmap(path)
                if not pixmap.isNull():
                    frames.append(pixmap)
            if frames:
                sequences[action] = frames
        return sequences

    def _load_run_frames(self) -> List[QPixmap]:
        """按文件名顺序加载当前启用的 V4 跑步完整帧。"""

        frame_root = self._asset_root() / "sprites" / "actions" / "run-cycle-v4"
        frames = []
        for path in sorted(frame_root.glob("run-*.png")):
            pixmap = self._load_pixmap(path)
            if not pixmap.isNull():
                frames.append(pixmap)
        return frames

    def _load_directional_run_frames(self) -> dict:
        """加载角色独立绘制的左右跑步帧；旧素材包仍使用镜像回退。"""

        action_root = self._asset_root() / "sprites" / "actions"
        directional = {}
        for direction, folder_name in ((1, "run-cycle-right"), (-1, "run-cycle-left")):
            frames = []
            for path in sorted((action_root / folder_name).glob("run-*.png")):
                pixmap = self._load_pixmap(path)
                if not pixmap.isNull():
                    frames.append(pixmap)
            if frames:
                directional[direction] = frames
        return directional

    def _current_run_frames(self) -> List[QPixmap]:
        """按当前移动方向选择独立动画，没有时回退到通用跑步序列。"""

        return self.directional_run_frames.get(self.walk_direction, self.run_frames)

    def _reload_pet_assets(self) -> None:
        """重新加载当前素材包，并重置动画位置避免切换时跳帧。"""

        self.pixmap_alpha_bounds.clear()
        self.sprite_pixmap = self._load_sprite()
        self.action_pixmaps = self._load_action_sprites()
        self.action_sequences = self._load_action_sequences()
        self.run_frames = self._load_run_frames()
        self.directional_run_frames = self._load_directional_run_frames()
        self.run_frame_position = 0.0
        self.motion_pose = "idle"
        self.update()

    @staticmethod
    def _resolve_speech_font_family() -> str:
        """寻找本机可用楷体，全部缺失时使用通用衬线字体。"""

        available = set(QFontDatabase().families())
        for family in SPEECH_FONT_FAMILIES:
            if family in available:
                return family
        return "serif"

    def _restore_position(self) -> None:
        """恢复上次位置；首次启动时放在主屏幕右下角。"""

        if self.config.x is not None and self.config.y is not None:
            self.move(int(self.config.x), int(self.config.y))
            return

        screen = QApplication.primaryScreen()
        if not screen:
            self.move(80, 80)
            return

        rect = screen.availableGeometry()
        self.move(
            rect.right() - self.width() - 32,
            rect.bottom() - self.height() - 32,
        )

    def _persist_position(self) -> None:
        """把当前窗口位置写回用户配置。"""

        pos = self.pos()
        self.config.x = pos.x()
        self.config.y = pos.y()
        save_config(self.config, self.config_path)

    def _tick(self) -> None:
        """推进一次主循环：状态、位移、动画、粒子和自动行为。"""

        self.frame += 1
        now = time.monotonic()
        # 限制最大时间增量，防止系统卡顿后动画一次跳过大量帧。
        elapsed = min(0.05, max(0.0, now - self.last_tick_at))
        self.last_tick_at = now
        if (
            self.mode == "drag_walk"
            and self.motion_pose in ("jump", "land", "drop")
            and now > self.motion_pose_until
        ):
            self.motion_pose = "run"
        self._update_follow_cursor(now)
        self._update_walk_motion(elapsed)
        self._update_run_animation(elapsed)
        self._update_particles()

        # 部分窗口管理器会在新窗口出现后改变层级，定期 raise 可重新确认置顶。
        if (
            self.config.always_on_top
            and self.isVisible()
            and QApplication.platformName() != "offscreen"
            and QApplication.activePopupWidget() is None
            and QApplication.activeModalWidget() is None
            and now - self.last_raise_at >= TOPMOST_RAISE_SECONDS
        ):
            self.raise_()
            self.last_raise_at = now

        # 随机眨眼使用帧计数，避免每次启动呈现完全相同的节奏。
        if self.frame >= self.next_blink_frame:
            self.blink_frames = 5
            self.next_blink_frame = self.frame + random.randint(90, 190)
        elif self.blink_frames > 0:
            self.blink_frames -= 1

        if self.mode != "idle" and now > self.mode_until and not self.walk_target_pos:
            self._set_mode("idle", 0.0)

        # 只有空闲时才随机说话和做动作，不打断用户主动交互。
        if now > self.next_thought_at and self.mode == "idle":
            self.say(random.choice(MESSAGES), seconds=3.0)
            self.next_thought_at = now + random.uniform(9.0, 18.0)

        if now > self.next_action_at and self.mode == "idle" and not self.dragging:
            random.choice((self.jump, self.dance, self.shy))()
            self.next_action_at = now + random.uniform(14.0, 26.0)

        self.update()

    def _update_run_animation(self, elapsed: float) -> None:
        """按移动强度推进 V4 帧序列，实际播放范围约为 26-46 FPS。"""

        if self.mode != "drag_walk" or self.motion_pose in ("jump", "land", "drop"):
            return
        # 快速拖动时提高脚步更替速度，但不改变 V4 图片本身。
        frames_per_second = 26.0 + self.walk_intensity * 20.0
        self.run_frame_position += elapsed * frames_per_second

    def say(self, text: str, seconds: float = 3.5) -> None:
        """显示一条有截止时间的气泡消息。"""

        self.message = text
        self.message_until = time.monotonic() + seconds
        self.update()

    def _set_mode(self, mode: str, seconds: float) -> None:
        """切换动作状态，并记录统一的开始时间和结束时间。"""

        self.mode = mode
        self.mode_started_at = time.monotonic()
        self.mode_until = self.mode_started_at + seconds

    # 以下公开方法对应右键菜单、托盘菜单或自动行为可触发的动作。
    def wave(self) -> None:
        self._set_mode("wave", 3.0)
        self._spawn_particles("sparkle", 7, 218, 95)
        self.say("挥挥手", seconds=2.4)

    def victory(self) -> None:
        """播放保留的经典比耶姿势。"""

        self._set_mode("victory", 2.8)
        self._spawn_particles("star", 10, 205, 105)
        self.say("耶", seconds=2.0)

    def sleep(self) -> None:
        self.walk_target_pos = None
        self._set_mode("sleep", 7.5)
        self._spawn_particles("bubble", 5, 210, 70)
        self.say("晚安，打个盹", seconds=2.8)

    def dance(self) -> None:
        self._set_mode("dance", 4.0)
        self._spawn_particles("star", 12, 145, 110)
        self.say("摇一摇", seconds=2.6)

    def poke(self) -> None:
        self._set_mode("poke", 1.2)
        self._spawn_particles("heart", 6, 150, 85)
        self.say(random.choice(["嘿嘿", "摸摸头", "充电成功"]), seconds=1.4)

    def jump(self) -> None:
        self._set_mode("jump", 1.35)
        self._spawn_particles("sparkle", 10, 150, 250)
        self.say("起飞", seconds=1.2)

    def shy(self) -> None:
        self._set_mode("shy", 2.8)
        self._spawn_particles("heart", 12, 150, 120)
        self.say("贴贴", seconds=1.8)

    def spin(self) -> None:
        self._set_mode("spin", 2.2)
        self._spawn_particles("star", 14, 150, 160)
        self.say("转圈圈", seconds=1.2)

    def feed(self) -> None:
        self._set_mode("feed", 3.0)
        self._spawn_particles("snack", 8, 112, 242)
        self.say(random.choice(["好吃", "谢谢投喂", "能量 +1"]), seconds=1.8)

    def walk_around(self) -> None:
        """在屏幕可用区域内随机选择一个较近的散步目标。"""

        screen = QApplication.primaryScreen()
        if not screen:
            return

        rect = screen.availableGeometry()
        current = self.pos()
        margin = 16
        max_x = max(rect.left() + margin, rect.right() - self.width() - margin)
        max_y = max(rect.top() + margin, rect.bottom() - self.height() - margin)

        direction = random.choice([-1, 1])
        if current.x() < rect.left() + 120:
            direction = 1
        elif current.x() > rect.right() - self.width() - 120:
            direction = -1

        target_x = max(rect.left() + margin, min(max_x, current.x() + direction * random.randint(300, 480)))
        target_y = max(rect.top() + margin, min(max_y, current.y() + random.randint(-46, 46)))
        self._start_walk_to(QPoint(target_x, target_y), "出去散散步", seconds=3.2, motion_kind="stroll")

    def toggle_follow_cursor(self) -> None:
        """切换自动跟随鼠标，并立即持久化开关状态。"""

        self.follow_cursor_enabled = not self.follow_cursor_enabled
        self.config.follow_cursor = self.follow_cursor_enabled
        save_config(self.config, self.config_path)
        if self.follow_cursor_enabled:
            self._set_mode("curious", 1.0)
            self.say("我跟着你", seconds=1.8)
        else:
            self.walk_target_pos = None
            self.walk_motion_kind = "idle"
            self.say("我待在这里", seconds=1.8)

    def reset_position(self) -> None:
        self.config.x = None
        self.config.y = None
        self.walk_target_pos = None
        self._restore_position()
        self._persist_position()

    def set_scale(self, scale: float) -> None:
        """以窗口中心为锚点缩放，避免缩放时角色明显跳位。"""

        old_center = self.geometry().center()
        self.config.scale = max(MIN_SCALE, min(MAX_SCALE, round(scale, 2)))
        self._resize_to_scale()
        self.move(old_center - self.rect().center())
        self._persist_position()

    def set_opacity_level(self, opacity: float) -> None:
        self.config.opacity = max(0.55, min(1.0, round(opacity, 2)))
        self.setWindowOpacity(self.config.opacity)
        save_config(self.config, self.config_path)

    def toggle_always_on_top(self) -> None:
        self.config.always_on_top = not self.config.always_on_top
        save_config(self.config, self.config_path)
        self._apply_window_flags(show_after=True)
        if self.config.always_on_top:
            self.say("我会一直在最前面", seconds=2.0)
        else:
            self.say("取消始终置顶", seconds=1.8)

    def switch_builtin_pet(self, pet_id: str) -> None:
        """切换内置角色；用户导入的素材包只取消选中，不会被删除。"""

        if pet_id not in BUILTIN_PETS:
            return
        if not self.config.pet_pack and self.config.builtin_pet == pet_id:
            self.say("我就在这里", seconds=1.5)
            return
        self.config.pet_pack = None
        self.config.builtin_pet = pet_id
        save_config(self.config, self.config_path)
        self._reload_pet_assets()
        self._set_mode("wave", 2.6)
        self.say(BUILTIN_PETS[pet_id][2], seconds=2.4)

    @staticmethod
    def _discover_user_pet_packs(root: Path = USER_PET_ROOT) -> List[Tuple[Path, str]]:
        """读取用户素材目录，返回可以直接切换的有效角色包。"""

        root = Path(root).expanduser()
        if not root.is_dir():
            return []
        packs = []
        for pack_root in root.iterdir():
            if not pack_root.is_dir() or not PetWindow._is_valid_pet_pack(pack_root):
                continue
            display_name = pack_root.name
            try:
                manifest = json.loads((pack_root / "manifest.json").read_text(encoding="utf-8"))
                display_name = str(manifest.get("display_name", display_name)).strip() or display_name
            except (OSError, json.JSONDecodeError, TypeError):
                pass
            packs.append((pack_root.resolve(), display_name))
        return sorted(packs, key=lambda item: (item[1].casefold(), item[0].name))

    def switch_user_pet(self, pack_root: Path, display_name: str = "") -> None:
        """切回已经生成的用户角色，不修改或删除该素材包。"""

        pack_root = Path(pack_root).expanduser().resolve()
        if not self._is_valid_pet_pack(pack_root):
            self.say("这个角色素材不完整", seconds=2.2)
            return
        current_pack = Path(self.config.pet_pack).expanduser().resolve() if self.config.pet_pack else None
        if current_pack == pack_root:
            self.say("我就在这里", seconds=1.5)
            return
        self.config.pet_pack = str(pack_root)
        save_config(self.config, self.config_path)
        self._reload_pet_assets()
        self._set_mode("wave", 2.6)
        self.say(f"{display_name or pack_root.name}回来啦", seconds=2.4)

    @staticmethod
    def _is_managed_user_pet_pack(pack_root: Path, root: Path = USER_PET_ROOT) -> bool:
        """只有用户角色根目录内的直接子目录允许由应用删除。"""

        try:
            resolved_root = Path(root).expanduser().resolve()
            resolved_pack = Path(pack_root).expanduser().resolve()
            relative = resolved_pack.relative_to(resolved_root)
        except (OSError, ValueError):
            return False
        return len(relative.parts) == 1 and resolved_pack.is_dir()

    def delete_current_user_pet(self) -> None:
        """确认后删除当前用户角色，并安全切回内置的一二。"""

        if not self.config.pet_pack:
            self.say("当前是内置角色", seconds=1.8)
            return
        pack_root = Path(self.config.pet_pack).expanduser().resolve()
        if not self._is_managed_user_pet_pack(pack_root):
            QMessageBox.warning(
                self,
                "无法删除角色",
                "只能删除角色工坊保存在用户角色目录中的素材包。",
            )
            return
        display_name = pack_root.name
        try:
            manifest = json.loads((pack_root / "manifest.json").read_text(encoding="utf-8"))
            display_name = str(manifest.get("display_name", display_name)).strip() or display_name
        except (OSError, json.JSONDecodeError, TypeError):
            pass
        answer = QMessageBox.question(
            self,
            "删除自定义角色",
            f"确定永久删除“{display_name}”及其全部动作素材吗？此操作无法撤销。",
            QMessageBox.Yes | QMessageBox.No,
            QMessageBox.No,
        )
        if answer != QMessageBox.Yes:
            return

        try:
            shutil.rmtree(pack_root)
        except OSError as error:
            QMessageBox.critical(self, "删除角色失败", f"无法删除角色素材：{error}")
            return
        self.config.pet_pack = None
        self.config.builtin_pet = "yier"
        save_config(self.config, self.config_path)
        self._reload_pet_assets()
        self._set_mode("wave", 2.0)
        self.say(f"已删除{display_name}", seconds=2.2)

    def configure_image_api(self) -> bool:
        """配置图生图密钥和兼容接口地址，不写入项目或角色包。"""

        current_key = load_image_api_key()
        api_key, accepted = QInputDialog.getText(
            self,
            "配置图生图",
            "输入 OpenAI API 密钥（仅保存在当前用户配置目录）：",
            QLineEdit.Password,
            current_key,
        )
        if not accepted:
            return bool(current_key)
        api_url, accepted = QInputDialog.getText(
            self,
            "配置图生图服务",
            "Images Edit 接口地址（默认 OpenAI，也可填写兼容服务或代理）：",
            QLineEdit.Normal,
            load_image_api_url(),
        )
        if not accepted:
            return bool(current_key)
        save_image_api_settings(api_key, api_url)
        self.say("图生图已配置" if api_key.strip() else "已清除图生图配置", seconds=2.2)
        return bool(api_key.strip())

    def import_pet_image(self, use_ai: bool = True) -> None:
        """选择参考图，在后台生成素材包并立即切换角色。"""

        if self.import_thread and self.import_thread.is_alive():
            self.say("角色还在生成中", seconds=2.0)
            return

        image_path, _selected_filter = QFileDialog.getOpenFileName(
            self,
            "选择角色图片",
            str(Path.home()),
            "图片文件 (*.png *.jpg *.jpeg *.webp *.bmp);;所有文件 (*)",
        )
        if not image_path:
            return

        api_key = ""
        if use_ai:
            api_key = load_image_api_key()
            if not api_key and not self.configure_image_api():
                QMessageBox.information(
                    self,
                    "未配置图生图",
                    "未配置 API 密钥。可以使用“快速本地创建角色”，或配置后再次使用 AI 图生图。",
                )
                return
            api_key = load_image_api_key()
            answer = QMessageBox.question(
                self,
                "生成完整动作",
                "将联网生成互动动作、16 帧跑步和八方向转身动画，通常需要一到数分钟，并会产生图像 API 费用。网络不可用时会自动创建本地动作版。继续吗？",
                QMessageBox.Yes | QMessageBox.No,
                QMessageBox.Yes,
            )
            if answer != QMessageBox.Yes:
                return

        self.import_progress = QProgressDialog(
            "正在准备角色素材",
            "",
            0,
            100,
            self,
        )
        self.import_progress.setWindowTitle("角色工坊")
        self.import_progress.setCancelButton(None)
        self.import_progress.setMinimumDuration(0)
        self.import_progress.setValue(1)
        self.import_progress.show()

        self.import_bridge = PetImportBridge(self)
        self.import_bridge.progress.connect(self._update_import_progress)
        self.import_bridge.finished.connect(self._finish_pet_import)
        self.import_bridge.failed.connect(self._fail_pet_import)

        def build() -> None:
            try:
                if use_ai:
                    result = generate_ai_pet_pack(
                        Path(image_path),
                        api_key,
                        progress=lambda percent, text: self.import_bridge.progress.emit(percent, text),
                    )
                else:
                    self.import_bridge.progress.emit(25, "正在提取角色主体")
                    result = generate_pet_pack(Path(image_path))
                    self.import_bridge.progress.emit(100, "本地动作生成完成")
                self.import_bridge.finished.emit(result)
            except Exception as error:
                self.import_bridge.failed.emit(str(error))

        self.import_thread = threading.Thread(target=build, daemon=True)
        self.import_thread.start()

    def _update_import_progress(self, percent: int, text: str) -> None:
        if self.import_progress:
            self.import_progress.setLabelText(text)
            self.import_progress.setValue(percent)

    def _finish_pet_import(self, result) -> None:
        if self.import_progress:
            self.import_progress.close()
        self.config.pet_pack = str(result.pack_root)
        save_config(self.config, self.config_path)
        self._reload_pet_assets()
        self._set_mode("jump", 1.35)
        self._spawn_particles("star", 14, 150, 130)
        background_text = "，背景已自动清理" if result.background_removed else ""
        message = result.notice or f"新角色就位{background_text}"
        self.say(message, seconds=4.0 if result.notice else 3.2)
        self.import_progress = None
        self.import_thread = None

    def _fail_pet_import(self, message: str) -> None:
        if self.import_progress:
            self.import_progress.close()
        QMessageBox.critical(self, "角色创建失败", message)
        self.import_progress = None
        self.import_thread = None

    def restore_default_pet(self) -> None:
        """清除自定义素材包选择并恢复内置默认角色一二。"""

        if not self.config.pet_pack and self.config.builtin_pet == "yier":
            self.say("已经是默认角色", seconds=1.8)
            return
        self.config.pet_pack = None
        self.config.builtin_pet = "yier"
        save_config(self.config, self.config_path)
        self._reload_pet_assets()
        self._set_mode("wave", 2.0)
        self.say("一二回来啦", seconds=2.2)

    @staticmethod
    def open_pet_pack_folder() -> None:
        """在文件管理器中打开用户角色素材目录。"""

        USER_PET_ROOT.mkdir(parents=True, exist_ok=True)
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(USER_PET_ROOT)))

    def paintEvent(self, _event) -> None:
        """依次绘制角色、粒子和不参与逻辑画布缩放的文字气泡。"""

        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing, True)
        painter.setRenderHint(QPainter.SmoothPixmapTransform, True)
        painter.scale(self.width() / BASE_WIDTH, self.height() / BASE_HEIGHT)
        self._draw_pet(painter)
        self._draw_particles(painter)
        painter.resetTransform()
        self._draw_bubble(painter)

    def mousePressEvent(self, event) -> None:
        if event.button() == Qt.LeftButton:
            # 按下时只进入候选拖拽；移动超过 4 像素后才算真正拖动。
            self.dragging = True
            self.drag_started = False
            self.press_global_pos = QPoint(event.globalPos())
            self.drag_offset = event.globalPos() - self.frameGeometry().topLeft()
            self.last_drag_global_pos = QPoint(event.globalPos())
            self.last_drag_event_at = time.monotonic()
            self.drag_speed = 0.0
            self.motion_pose = "idle"
            self.last_drag_vertical_pose = ""
            self.last_drag_vertical_at = 0.0
            self.run_frame_position = 0.0
            event.accept()
            return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event) -> None:
        if self.dragging and event.buttons() & Qt.LeftButton:
            now = time.monotonic()
            elapsed = max(0.001, now - self.last_drag_event_at)
            delta = event.globalPos() - self.last_drag_global_pos
            instant_speed = math.hypot(delta.x(), delta.y()) / elapsed
            # 指数平滑可抑制鼠标事件间隔不均造成的速度抖动。
            self.drag_speed = self.drag_speed * 0.62 + instant_speed * 0.38

            # 横向输入可以立即打断跳跃/蹲下保持，避免角色仍蹲着横向滑动。
            motion_intent = drag_motion_intent(delta)
            if motion_intent == "run":
                if self.motion_pose != "run":
                    self.run_frame_position = 0.0
                self.motion_pose = "run"
                self.motion_pose_until = now
                self.last_drag_vertical_pose = ""
                self.last_drag_vertical_at = 0.0
            elif motion_intent == "jump":
                self.motion_pose = "jump"
                self.motion_pose_until = now + DRAG_JUMP_HOLD_SECONDS
                self.last_drag_vertical_pose = "jump"
                self.last_drag_vertical_at = now
                if self.frame % 4 == 0:
                    self._spawn_particles("sparkle", 2, 150, 278)
            elif motion_intent == "drop":
                self.motion_pose = "drop"
                self.motion_pose_until = now + DRAG_LAND_HOLD_SECONDS
                self.last_drag_vertical_pose = "drop"
                self.last_drag_vertical_at = now
            elif now > self.motion_pose_until:
                self.motion_pose = "run"

            self.last_drag_global_pos = QPoint(event.globalPos())
            self.last_drag_event_at = now
            if (event.globalPos() - self.press_global_pos).manhattanLength() > 4:
                self.drag_started = True
            self._start_walk_to(
                event.globalPos() - self.drag_offset,
                seconds=0.0,
                motion_kind="drag",
            )
            self._update_walk_motion(min(0.032, max(0.008, elapsed)))
            event.accept()
            return
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event) -> None:
        if event.button() == Qt.LeftButton and self.dragging:
            self.dragging = False
            self.drag_speed = 0.0
            if not self.drag_started:
                # 没有形成拖动时按轻点处理。
                self.walk_target_pos = None
                self.motion_pose = "idle"
                self.poke()
                self._persist_position()
            elif self.walk_target_pos is None:
                self._persist_position()
            else:
                # 拖动结束保留落地姿态，让动作有可读的收尾。
                now = time.monotonic()
                recent_vertical_pose = (
                    self.last_drag_vertical_pose
                    if now - self.last_drag_vertical_at <= 0.95
                    else ""
                )
                release_pose = "drop" if recent_vertical_pose == "drop" else "land"
                self.motion_pose = release_pose
                hold_seconds = (
                    RELEASE_LAND_HOLD_SECONDS
                    if release_pose == "drop"
                    else RELEASE_JUMP_HOLD_SECONDS
                )
                self.motion_pose_until = now + hold_seconds
                self.mode_until = now + hold_seconds + 0.16
                self._spawn_particles("sparkle", 4, 150, 286)
            event.accept()
            return
        super().mouseReleaseEvent(event)

    def mouseDoubleClickEvent(self, event) -> None:
        if event.button() == Qt.LeftButton:
            self.wave()
            event.accept()
            return
        super().mouseDoubleClickEvent(event)

    def enterEvent(self, event) -> None:
        if self.mode == "idle":
            self._set_mode("curious", 0.9)
        super().enterEvent(event)

    def wheelEvent(self, event) -> None:
        delta = event.angleDelta().y()
        if delta:
            self.set_scale(self.config.scale + (0.05 if delta > 0 else -0.05))
            event.accept()
        super().wheelEvent(event)

    def contextMenuEvent(self, event) -> None:
        """按当前配置动态构造桌宠右键菜单。"""

        menu = QMenu(self)

        pet_menu = menu.addMenu("切换角色")
        for pet_id, (label, _folder, _message) in BUILTIN_PETS.items():
            action = pet_menu.addAction(label)
            action.setCheckable(True)
            action.setChecked(not self.config.pet_pack and self.config.builtin_pet == pet_id)
            action.triggered.connect(
                lambda _checked=False, selected_pet=pet_id: self.switch_builtin_pet(selected_pet)
            )

        user_pets = self._discover_user_pet_packs()
        user_menu = pet_menu.addMenu("我的角色")
        if not user_pets:
            empty_action = user_menu.addAction("暂无已生成角色")
            empty_action.setEnabled(False)
        current_pack = Path(self.config.pet_pack).expanduser().resolve() if self.config.pet_pack else None
        for pack_root, display_name in user_pets:
            action = user_menu.addAction(display_name)
            action.setCheckable(True)
            action.setChecked(current_pack == pack_root)
            action.triggered.connect(
                lambda _checked=False, selected_root=pack_root, selected_name=display_name: self.switch_user_pet(
                    selected_root,
                    selected_name,
                )
            )

        menu.addSeparator()

        wave_action = menu.addAction("挥挥手")
        wave_action.triggered.connect(self.wave)

        victory_action = menu.addAction("比个耶")
        victory_action.triggered.connect(self.victory)

        sleep_action = menu.addAction("打个盹")
        sleep_action.triggered.connect(self.sleep)

        dance_action = menu.addAction("摇一摇")
        dance_action.triggered.connect(self.dance)

        walk_action = menu.addAction("散步一下")
        walk_action.triggered.connect(self.walk_around)

        poke_action = menu.addAction("摸摸头")
        poke_action.triggered.connect(self.poke)

        jump_action = menu.addAction("跳一下")
        jump_action.triggered.connect(self.jump)

        shy_action = menu.addAction("贴贴害羞")
        shy_action.triggered.connect(self.shy)

        spin_action = menu.addAction("转圈圈")
        spin_action.triggered.connect(self.spin)

        feed_action = menu.addAction("喂点心")
        feed_action.triggered.connect(self.feed)

        menu.addSeparator()

        workshop_menu = menu.addMenu("角色工坊")
        import_action = workshop_menu.addAction("AI 图生图创建角色...")
        import_action.triggered.connect(lambda _checked=False: self.import_pet_image(True))

        local_import_action = workshop_menu.addAction("快速本地创建角色...")
        local_import_action.triggered.connect(lambda _checked=False: self.import_pet_image(False))

        configure_ai_action = workshop_menu.addAction("配置图生图服务...")
        configure_ai_action.triggered.connect(self.configure_image_api)

        restore_pet_action = workshop_menu.addAction("恢复默认角色")
        restore_pet_action.setEnabled(bool(self.config.pet_pack) or self.config.builtin_pet != "yier")
        restore_pet_action.triggered.connect(self.restore_default_pet)

        open_packs_action = workshop_menu.addAction("打开角色素材目录")
        open_packs_action.triggered.connect(self.open_pet_pack_folder)

        delete_pet_action = workshop_menu.addAction("删除当前自定义角色...")
        delete_pet_action.setEnabled(
            bool(self.config.pet_pack)
            and self._is_managed_user_pet_pack(Path(self.config.pet_pack))
        )
        delete_pet_action.triggered.connect(self.delete_current_user_pet)

        menu.addSeparator()

        larger_action = menu.addAction("放大")
        larger_action.triggered.connect(lambda: self.set_scale(self.config.scale + 0.1))

        smaller_action = menu.addAction("缩小")
        smaller_action.triggered.connect(lambda: self.set_scale(self.config.scale - 0.1))

        opacity_menu = menu.addMenu("透明度")
        for label, value in [("100%", 1.0), ("90%", 0.9), ("75%", 0.75), ("60%", 0.6)]:
            action = opacity_menu.addAction(label)
            action.setCheckable(True)
            action.setChecked(abs(self.config.opacity - value) < 0.01)
            action.triggered.connect(lambda _checked=False, v=value: self.set_opacity_level(v))

        top_action = menu.addAction("始终显示在最前面")
        top_action.setCheckable(True)
        top_action.setChecked(self.config.always_on_top)
        top_action.triggered.connect(self.toggle_always_on_top)

        follow_action = menu.addAction("跟随鼠标")
        follow_action.setCheckable(True)
        follow_action.setChecked(self.follow_cursor_enabled)
        follow_action.triggered.connect(self.toggle_follow_cursor)

        reset_action = menu.addAction("回到右下角")
        reset_action.triggered.connect(self.reset_position)

        menu.addSeparator()

        quit_action = menu.addAction("退出")
        quit_action.triggered.connect(QApplication.instance().quit)

        menu.exec_(event.globalPos())

    def closeEvent(self, event) -> None:
        self._persist_position()
        event.accept()

    def _start_walk_to(
        self,
        target: QPoint,
        text: str = "",
        seconds: float = 1.5,
        motion_kind: str = "walk",
    ) -> None:
        """设置移动目标；拖拽、散步和跟随鼠标共用该入口。"""

        self.walk_target_pos = self._clamp_window_pos(QPoint(target))
        self.walk_motion_kind = motion_kind
        self._set_mode("drag_walk", 0.4)
        if text and seconds > 0:
            self.say(text, seconds=seconds)

    def _clamp_window_pos(self, point: QPoint) -> QPoint:
        """把目标位置限制在主屏幕可用区域内。"""

        screen = QApplication.primaryScreen()
        if not screen:
            return point

        rect = screen.availableGeometry()
        margin = 6
        x = max(rect.left() + margin, min(point.x(), rect.right() - self.width() - margin))
        # 窗口上半部包含气泡和透明留白。按角色真实可见顶部限制位置，
        # 允许透明区域移出屏幕，角色本体才能真正贴近屏幕上沿。
        visible_top_px = self.visible_pet_top_logical * self._window_scale()
        min_y = rect.top() + margin - round(visible_top_px)
        y = max(min_y, min(point.y(), rect.bottom() - self.height() - margin))
        return QPoint(x, y)

    def _update_follow_cursor(self, now: float) -> None:
        """按固定间隔检查鼠标距离，远离时才发起追赶。"""

        if not self.follow_cursor_enabled or self.dragging or self.mode == "sleep":
            return
        if now - self.last_follow_update < FOLLOW_UPDATE_SECONDS:
            return

        cursor = QCursor.pos()
        sample_elapsed = max(0.001, now - self.last_cursor_sample_at)
        raw_velocity_x = (cursor.x() - self.last_cursor_pos.x()) / sample_elapsed
        raw_velocity_y = (cursor.y() - self.last_cursor_pos.y()) / sample_elapsed
        self.follow_velocity_x = self.follow_velocity_x * 0.68 + raw_velocity_x * 0.32
        self.follow_velocity_y = self.follow_velocity_y * 0.68 + raw_velocity_y * 0.32
        self.last_cursor_pos = QPoint(cursor)
        self.last_cursor_sample_at = now
        center = self.frameGeometry().center()
        distance = math.hypot(cursor.x() - center.x(), cursor.y() - center.y())
        if distance < FOLLOW_STOP_DISTANCE:
            self.walk_target_pos = None
            self.walk_motion_kind = "idle"
            return

        predicted_x = cursor.x() + max(-90.0, min(90.0, self.follow_velocity_x * FOLLOW_PREDICTION_SECONDS))
        predicted_y = cursor.y() + max(-70.0, min(70.0, self.follow_velocity_y * FOLLOW_PREDICTION_SECONDS))
        target = QPoint(round(predicted_x - self.width() / 2), round(predicted_y - self.height() / 2))
        self._start_walk_to(target, seconds=0.0, motion_kind="follow")
        self.last_follow_update = now

    def _update_walk_motion(self, elapsed: float = FRAME_MS / 1000.0) -> None:
        """用帧率无关的速度限制平滑追赶目标点。"""

        if self.walk_target_pos is None:
            self.walk_intensity = max(0.0, self.walk_intensity - 0.08)
            return

        current = self.pos()
        dx = self.walk_target_pos.x() - current.x()
        dy = self.walk_target_pos.y() - current.y()
        distance = math.hypot(dx, dy)

        snap_distance = 3.0 if self.dragging else 1.5
        if distance <= snap_distance:
            self.move(self.walk_target_pos)
            self.walk_target_pos = None
            self.walk_motion_kind = "idle"
            self.walk_intensity = 0.0
            if not self.dragging:
                self._persist_position()
            return

        # 跟随需要快速到位；散步刻意限制速度，保证动作有足够展示时间。
        if self.dragging or self.walk_motion_kind == "drag":
            catchup = DRAG_CATCHUP_FACTOR
            min_step = DRAG_MIN_STEP
            step = min(distance, max(min_step, distance * catchup))
        elif self.walk_motion_kind == "follow":
            elapsed = min(0.04, max(0.006, elapsed))
            response_step = distance * (1.0 - math.exp(-FOLLOW_RESPONSE * elapsed))
            min_step = FOLLOW_MIN_SPEED * elapsed
            max_step = FOLLOW_MAX_SPEED * elapsed
            step = min(distance, max(min_step, min(max_step, response_step)))
        elif self.walk_motion_kind == "stroll":
            step = min(distance, max(STROLL_MIN_STEP, min(STROLL_MAX_STEP, distance * STROLL_CATCHUP_FACTOR)))
        else:
            step = min(distance, max(6.0, distance * 0.42))
        next_x = current.x() + dx / distance * step
        next_y = current.y() + dy / distance * step
        self.move(round(next_x), round(next_y))

        if abs(dx) > 2:
            self.walk_direction = 1 if dx > 0 else -1
        # 强度同时参考剩余距离和鼠标速度，驱动帧率、起伏与尘埃。
        distance_intensity = max(0.22, distance / 120.0)
        speed_intensity = self.drag_speed / 920.0 if self.dragging else 0.0
        if self.walk_motion_kind == "stroll":
            distance_intensity = min(0.58, max(0.32, distance / 480.0))
        self.walk_intensity = min(1.0, max(distance_intensity, speed_intensity))
        cadence = step / 14.0 + self.walk_intensity * 0.18
        self.walk_phase += min(1.35, max(0.38, cadence))
        self.mode = "drag_walk"
        self.mode_until = time.monotonic() + (0.45 if self.walk_motion_kind == "stroll" else 0.25)
        if self.motion_pose not in ("jump", "land", "drop"):
            self.motion_pose = "run"
        if self.frame % (6 if self.walk_intensity > 0.72 else 10) == 0:
            self._spawn_particles("dust", 1, 150 - self.walk_direction * 42, 292)

    def _update_particles(self) -> None:
        """更新粒子位置、重力和剩余寿命，并清除过期粒子。"""

        if not self.particles:
            return

        updated = []
        for particle in self.particles:
            particle.life -= FRAME_MS / 1000.0
            if particle.life <= 0:
                continue
            particle.x += particle.vx
            particle.y += particle.vy
            particle.vy += 0.035
            updated.append(particle)
        self.particles = updated

    def _spawn_particles(self, kind: str, count: int, x: float, y: float) -> None:
        """在指定逻辑坐标附近生成一组带随机速度的粒子。"""

        palettes = {
            "heart": [(255, 117, 136), (255, 151, 170), (255, 188, 199)],
            "star": [(255, 206, 85), (255, 236, 143), (255, 164, 87)],
            "sparkle": [(255, 229, 133), (255, 255, 255), (255, 189, 120)],
            "bubble": [(178, 223, 255), (224, 242, 255), (255, 255, 255)],
            "snack": [(255, 205, 112), (255, 230, 163), (255, 170, 91)],
            "dust": [(230, 199, 134), (246, 224, 170), (213, 180, 116)],
        }
        palette = palettes.get(kind, palettes["sparkle"])
        for _ in range(count):
            self.particles.append(
                Particle(
                    kind=kind,
                    x=x + random.uniform(-20, 20),
                    y=y + random.uniform(-12, 12),
                    vx=random.uniform(-1.2, 1.2),
                    vy=random.uniform(-2.5, -0.4),
                    life=random.uniform(0.55, 1.25),
                    ttl=1.25,
                    size=random.uniform(5.0, 12.0),
                    color=random.choice(palette),
                )
            )

    def _draw_pet(self, painter: QPainter) -> None:
        """绘制角色整体浮动，并在图片缺失时使用矢量备用造型。"""

        bob = 0.0
        if self.mode == "dance":
            bob = math.sin(self.frame / 2.6) * 8
        elif self.mode == "jump":
            bob = -abs(math.sin(self._mode_progress() * math.pi)) * 46
        elif self.mode == "sleep":
            bob = math.sin(self.frame / 42.0) * 2
        else:
            bob = math.sin(self.frame / 24.0) * 4

        self.current_pet_offset_y = 8.0 + bob
        painter.save()
        painter.translate(0, self.current_pet_offset_y)

        if not self.sprite_pixmap.isNull():
            self._draw_sprite_pet(painter)
            painter.restore()
            return

        self._draw_shadow(painter)
        self._draw_back_parts(painter)
        self._draw_body(painter)
        self._draw_face(painter)
        self._draw_clothes_and_bag(painter)
        self._draw_front_arm(painter)

        painter.restore()

    def _draw_sprite_pet(self, painter: QPainter) -> None:
        """根据当前状态变换画布，并选择对应的完整角色图片。"""

        window_scale = self._window_scale()
        stage_top = self._sprite_stage_top()
        target = QRectF(24, stage_top, BASE_WIDTH - 48, 340.0 - stage_top)
        if self.mode == "dance":
            painter.translate(math.sin(self.frame / 3.2) * 5, 0)
            painter.rotate(math.sin(self.frame / 4.0) * 3.2)
        elif self.mode == "drag_walk":
            # 围绕画布中心镜像整张图片，避免方向切换后位置偏移。
            painter.translate(BASE_WIDTH / 2, BASE_HEIGHT / 2)
            if self.walk_direction < 0 and not self.directional_run_frames.get(-1):
                painter.scale(-1, 1)
            if self.motion_pose == "run":
                # V4 仅增加轻微起伏和前倾，不改变素材的腿长与透视。
                cycle = self.run_frame_position / max(1, len(self._current_run_frames())) * math.tau
                vertical_bounce = abs(math.sin(cycle)) * 2.2 * self.walk_intensity
                lean = 1.2 + self.walk_intensity * 1.8
                painter.rotate(lean)
                painter.translate(-BASE_WIDTH / 2, -BASE_HEIGHT / 2 - vertical_bounce)
            else:
                painter.translate(-BASE_WIDTH / 2, -BASE_HEIGHT / 2)
        elif self.mode == "wave":
            painter.translate(math.sin(self.frame / 5.0) * 2.5, 0)
        elif self.mode == "victory":
            painter.translate(0, -abs(math.sin(self.frame / 8.0)) * 2.0)
        elif self.mode == "curious":
            center = target.center()
            painter.translate(center.x(), center.y())
            painter.scale(1.025, 1.025)
            painter.translate(-center.x(), -center.y())
        elif self.mode == "poke":
            center = target.center()
            pulse = math.sin(self._mode_progress() * math.pi)
            painter.translate(center.x(), center.y())
            painter.scale(1.0 + 0.045 * pulse, 1.0 - 0.035 * pulse)
            painter.translate(-center.x(), -center.y())
        elif self.mode == "jump":
            center = target.center()
            squash = math.sin(self._mode_progress() * math.pi)
            painter.translate(center.x(), center.y())
            painter.scale(1.0 - 0.03 * squash, 1.0 + 0.04 * squash)
            painter.translate(-center.x(), -center.y())
        elif self.mode == "shy":
            center = target.center()
            painter.translate(center.x(), center.y())
            painter.rotate(math.sin(self.frame / 8.0) * 2.5 - 2.0)
            painter.scale(0.985, 0.985)
            painter.translate(-center.x(), -center.y())
        elif self.mode == "spin":
            turn_phase = self._mode_progress() * math.tau
            painter.translate(0, -abs(math.sin(turn_phase)) * 2.5)
            # 转身素材本身包含正面、侧面和背面，不再对图片做纸片式压扁。
        elif self.mode == "feed":
            center = target.center()
            pulse = math.sin(self._mode_progress() * math.pi * 2)
            painter.translate(center.x(), center.y())
            painter.scale(1.0 + 0.025 * pulse, 1.0 + 0.025 * pulse)
            painter.translate(-center.x(), -center.y())
        elif self.mode == "sleep":
            sleep_top = max(48.0, 49.0 / window_scale)
            target = QRectF(32, sleep_top, BASE_WIDTH - 64, 340.0 - sleep_top)

        painter.setPen(Qt.NoPen)
        painter.setBrush(QColor(95, 74, 44, 42))
        shadow_width = 142.0
        if self.mode == "jump" or self.motion_pose == "jump":
            shadow_width = 104.0
        elif self.motion_pose in ("land", "drop"):
            shadow_width = 158.0
        elif self.mode == "spin":
            turn_depth = abs(math.cos(self._mode_progress() * math.tau))
            shadow_width *= 0.62 + turn_depth * 0.38
        painter.drawEllipse(QRectF((BASE_WIDTH - shadow_width) / 2, 326, shadow_width, 18))
        if self.mode == "drag_walk":
            puff_alpha = int(26 + 40 * self.walk_intensity)
            painter.setBrush(QColor(255, 234, 174, puff_alpha))
            puff_offset = math.sin(self.walk_phase) * 8
            if self.motion_pose != "jump":
                painter.drawEllipse(QRectF(82 + puff_offset, 326, 22, 8))
                painter.drawEllipse(QRectF(180 - puff_offset, 328, 24, 7))

        pose = self._sprite_pose()
        run_frames = self._current_run_frames()
        if pose == "run" and run_frames:
            # 浮点帧位置支持不同 FPS，并循环映射到当前素材包的全部图片。
            frame_index = int(self.run_frame_position) % len(run_frames)
            pixmap = run_frames[frame_index]
        else:
            pixmap = self._action_pixmap(pose)
        if pixmap is None:
            pixmap = self.sprite_pixmap
        self._draw_fitted_pixmap(painter, pixmap, target, airborne=pose == "jump")

    def _action_pixmap(self, pose: str) -> Optional[QPixmap]:
        """按动作自身帧率读取多帧素材，没有序列时回退到旧版单帧。"""

        frames = self.action_sequences.get(pose)
        if not frames:
            return self.action_pixmaps.get(pose)
        if pose == "spin":
            frame_index = min(
                len(frames) - 1,
                int(self._mode_progress() * len(frames)),
            )
            return frames[frame_index]
        elapsed = max(0.0, time.monotonic() - self.mode_started_at)
        frame_index = int(elapsed * ACTION_FPS.get(pose, 8.0))
        if pose in NON_LOOPING_ACTIONS:
            frame_index = min(frame_index, len(frames) - 1)
        else:
            frame_index %= len(frames)
        return frames[frame_index]

    def _sprite_pose(self) -> str:
        """把高层动作状态转换为需要显示的图片姿态。"""

        if self.mode == "drag_walk":
            if self.motion_pose in ("jump", "land", "drop") and time.monotonic() <= self.motion_pose_until:
                return self.motion_pose
            return "run"
        if self.mode == "jump":
            return "jump" if self._mode_progress() < 0.68 else "land"
        if self.mode in {
            "wave",
            "sleep",
            "dance",
            "poke",
            "curious",
            "shy",
            "spin",
            "feed",
            "victory",
        }:
            return self.mode
        return "idle"

    def _draw_fitted_pixmap(
        self,
        painter: QPainter,
        pixmap: QPixmap,
        stage: QRectF,
        airborne: bool = False,
    ) -> None:
        if pixmap.isNull():
            return

        destination = self._fitted_destination(pixmap, stage, airborne)
        alpha_bounds = self.pixmap_alpha_bounds.get(int(pixmap.cacheKey()))
        if alpha_bounds and pixmap.height() > 0:
            visible_top = destination.top() + destination.height() * alpha_bounds.top() / pixmap.height()
        else:
            visible_top = destination.top()
        self.visible_pet_top_logical = max(
            4.0,
            visible_top + self.current_pet_offset_y,
        )
        painter.drawPixmap(destination, pixmap, QRectF(pixmap.rect()))

    def _fitted_destination(
        self,
        pixmap: QPixmap,
        stage: QRectF,
        airborne: bool = False,
    ) -> QRectF:
        """按真实可见边界缩放角色，并将主体底部对齐到舞台基线。"""

        alpha_bounds = self.pixmap_alpha_bounds.get(int(pixmap.cacheKey()))
        if not alpha_bounds or alpha_bounds.width() <= 0 or alpha_bounds.height() <= 0:
            alpha_bounds = QRectF(pixmap.rect())
        scale = min(
            stage.width() / alpha_bounds.width(),
            stage.height() / alpha_bounds.height(),
        )
        if airborne:
            # 跳跃还会整体上移，略微收小以给耳朵和头顶留出安全边距。
            scale *= 0.92
        width = pixmap.width() * scale
        height = pixmap.height() * scale
        visible_width = alpha_bounds.width() * scale
        visible_height = alpha_bounds.height() * scale
        visible_left = stage.center().x() - visible_width / 2
        bottom = stage.bottom() - (5.0 if airborne else 0.0)
        left = visible_left - alpha_bounds.left() * scale
        top = bottom - visible_height - alpha_bounds.top() * scale
        return QRectF(left, top, width, height)

    def _mode_progress(self) -> float:
        """返回当前动作从 0 到 1 的归一化进度。"""

        now = time.monotonic()
        duration = max(0.001, self.mode_until - self.mode_started_at)
        return max(0.0, min(1.0, (now - self.mode_started_at) / duration))

    def _draw_particles(self, painter: QPainter) -> None:
        """按粒子类型绘制爱心、星星或基础几何形状。"""

        if not self.particles:
            return

        painter.save()
        painter.setPen(Qt.NoPen)
        for particle in self.particles:
            alpha = max(0, min(255, int(220 * (particle.life / particle.ttl))))
            color = QColor(*particle.color, alpha)
            painter.setBrush(color)
            size = particle.size
            if particle.kind == "heart":
                self._draw_heart(painter, particle.x, particle.y, size, color)
            elif particle.kind == "star":
                self._draw_star(painter, particle.x, particle.y, size, color)
            elif particle.kind == "snack":
                painter.drawRoundedRect(QRectF(particle.x, particle.y, size * 1.15, size * 0.82), 4, 4)
            else:
                painter.drawEllipse(QRectF(particle.x, particle.y, size, size))
        painter.restore()

    def _draw_heart(self, painter: QPainter, x: float, y: float, size: float, color: QColor) -> None:
        path = QPainterPath()
        s = size / 12.0
        path.moveTo(x + 6 * s, y + 11 * s)
        path.cubicTo(x - 2 * s, y + 5 * s, x + 1 * s, y - 1 * s, x + 6 * s, y + 3 * s)
        path.cubicTo(x + 11 * s, y - 1 * s, x + 14 * s, y + 5 * s, x + 6 * s, y + 11 * s)
        painter.setBrush(color)
        painter.drawPath(path)

    def _draw_star(self, painter: QPainter, x: float, y: float, size: float, color: QColor) -> None:
        path = QPainterPath()
        cx = x + size / 2
        cy = y + size / 2
        for i in range(10):
            radius = size / 2 if i % 2 == 0 else size / 4
            angle = -math.pi / 2 + i * math.pi / 5
            point_x = cx + math.cos(angle) * radius
            point_y = cy + math.sin(angle) * radius
            if i == 0:
                path.moveTo(point_x, point_y)
            else:
                path.lineTo(point_x, point_y)
        path.closeSubpath()
        painter.setBrush(color)
        painter.drawPath(path)

    def _draw_shadow(self, painter: QPainter) -> None:
        painter.setPen(Qt.NoPen)
        painter.setBrush(QColor(95, 74, 44, 46))
        painter.drawEllipse(QRectF(72, 322, 156, 24))

    def _draw_back_parts(self, painter: QPainter) -> None:
        yellow = QColor("#ffd45a")
        outline = QColor("#efaa35")

        painter.setPen(Qt.NoPen)
        painter.setBrush(yellow)

        left_ear = QPainterPath()
        left_ear.moveTo(88, 127)
        left_ear.cubicTo(55, 103, 63, 74, 109, 96)
        left_ear.cubicTo(116, 108, 108, 123, 88, 127)
        painter.drawPath(left_ear)

        right_ear = QPainterPath()
        right_ear.moveTo(212, 127)
        right_ear.cubicTo(245, 103, 237, 74, 191, 96)
        right_ear.cubicTo(184, 108, 192, 123, 212, 127)
        painter.drawPath(right_ear)

        painter.setBrush(QColor("#f9bf47"))
        painter.drawEllipse(QRectF(80, 104, 18, 21))
        painter.drawEllipse(QRectF(202, 104, 18, 21))

        pen = QPen(yellow, 24, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin)
        painter.setPen(pen)
        painter.drawLine(QPoint(88, 204), QPoint(67, 263))
        painter.setPen(Qt.NoPen)
        painter.drawEllipse(QRectF(56, 253, 27, 26))

        painter.setPen(QPen(outline, 2))
        painter.setBrush(Qt.NoBrush)
        painter.drawArc(QRectF(59, 257, 20, 18), 20 * 16, 110 * 16)

    def _draw_body(self, painter: QPainter) -> None:
        body_gradient = QLinearGradient(103, 55, 198, 315)
        body_gradient.setColorAt(0.0, QColor("#ffe978"))
        body_gradient.setColorAt(0.52, QColor("#ffd15a"))
        body_gradient.setColorAt(1.0, QColor("#f4b640"))

        body = QPainterPath()
        body.moveTo(150, 62)
        body.cubicTo(93, 62, 58, 104, 57, 169)
        body.cubicTo(55, 246, 83, 312, 124, 318)
        body.cubicTo(140, 321, 160, 321, 176, 318)
        body.cubicTo(217, 312, 245, 246, 243, 169)
        body.cubicTo(242, 104, 207, 62, 150, 62)
        body.closeSubpath()

        painter.setPen(QPen(QColor(227, 166, 49, 90), 2))
        painter.setBrush(body_gradient)
        painter.drawPath(body)

    def _draw_face(self, painter: QPainter) -> None:
        muzzle_gradient = QRadialGradient(150, 182, 76)
        muzzle_gradient.setColorAt(0.0, QColor("#ffae2b"))
        muzzle_gradient.setColorAt(0.82, QColor("#ff9817"))
        muzzle_gradient.setColorAt(1.0, QColor("#ef860c"))

        painter.setPen(Qt.NoPen)
        painter.setBrush(muzzle_gradient)
        painter.drawEllipse(QRectF(73, 145, 154, 91))

        self._draw_fruit(painter)
        self._draw_eyes(painter)
        self._draw_blush(painter)
        self._draw_mouth(painter)

    def _draw_fruit(self, painter: QPainter) -> None:
        leaf = QPainterPath()
        leaf.moveTo(160, 53)
        leaf.cubicTo(168, 34, 181, 36, 176, 58)
        leaf.cubicTo(171, 63, 165, 60, 160, 53)
        painter.setPen(Qt.NoPen)
        painter.setBrush(QColor("#68bf76"))
        painter.drawPath(leaf)

        fruit_gradient = QLinearGradient(121, 48, 181, 86)
        fruit_gradient.setColorAt(0.0, QColor("#ffbb48"))
        fruit_gradient.setColorAt(0.75, QColor("#ff8f13"))
        fruit_gradient.setColorAt(1.0, QColor("#e9740a"))
        painter.setBrush(fruit_gradient)
        painter.drawEllipse(QRectF(119, 47, 62, 36))

    def _draw_eyes(self, painter: QPainter) -> None:
        sleeping = self.mode == "sleep"
        blinking = self.blink_frames > 0

        if sleeping:
            painter.setPen(QPen(QColor("#513719"), 5, Qt.SolidLine, Qt.RoundCap))
            painter.drawArc(QRectF(86, 119, 48, 24), 200 * 16, 140 * 16)
            painter.drawArc(QRectF(166, 119, 48, 24), 200 * 16, 140 * 16)
            painter.setFont(QFont("Sans Serif", 14, QFont.Bold))
            painter.drawText(QRectF(208, 78, 48, 34), Qt.AlignCenter, "zZ")
            return

        if blinking:
            painter.setPen(QPen(QColor("#513719"), 5, Qt.SolidLine, Qt.RoundCap))
            painter.drawLine(QPoint(88, 130), QPoint(134, 130))
            painter.drawLine(QPoint(166, 130), QPoint(212, 130))
            return

        for cx in (110, 190):
            painter.setPen(QPen(QColor(104, 68, 23, 55), 2))
            painter.setBrush(QColor("#f8f6ef"))
            painter.drawEllipse(QRectF(cx - 29, 104, 58, 64))

            iris_gradient = QRadialGradient(cx - 8, 126, 27)
            iris_gradient.setColorAt(0.0, QColor("#334b91"))
            iris_gradient.setColorAt(0.72, QColor("#101833"))
            iris_gradient.setColorAt(1.0, QColor("#02050c"))
            painter.setPen(Qt.NoPen)
            painter.setBrush(iris_gradient)
            painter.drawEllipse(QRectF(cx - 20, 114, 40, 47))

            painter.setBrush(QColor("#ffffff"))
            painter.drawEllipse(QRectF(cx + 7, 116, 12, 12))
            painter.setBrush(QColor(255, 255, 255, 165))
            painter.drawEllipse(QRectF(cx - 10, 146, 8, 6))

    def _draw_blush(self, painter: QPainter) -> None:
        painter.setPen(Qt.NoPen)
        painter.setBrush(QColor(255, 121, 117, 86))
        painter.drawEllipse(QRectF(78, 170, 31, 16))
        painter.drawEllipse(QRectF(191, 170, 31, 16))

    def _draw_mouth(self, painter: QPainter) -> None:
        if self.mode == "sleep":
            painter.setPen(QPen(QColor("#6c3408"), 4, Qt.SolidLine, Qt.RoundCap))
            painter.drawLine(QPoint(140, 210), QPoint(160, 210))
            return

        painter.setPen(QPen(QColor("#56240f"), 5, Qt.SolidLine, Qt.RoundCap))
        painter.drawArc(QRectF(130, 194, 40, 28), 205 * 16, 130 * 16)
        painter.setPen(Qt.NoPen)
        painter.setBrush(QColor("#fff3df"))
        painter.drawRoundedRect(QRectF(142, 198, 16, 8), 4, 4)

    def _draw_clothes_and_bag(self, painter: QPainter) -> None:
        pants_gradient = QLinearGradient(92, 254, 208, 306)
        pants_gradient.setColorAt(0.0, QColor("#f7931e"))
        pants_gradient.setColorAt(1.0, QColor("#dd6d0e"))

        painter.setPen(Qt.NoPen)
        painter.setBrush(pants_gradient)
        painter.drawRoundedRect(QRectF(90, 252, 120, 54), 18, 18)

        painter.setBrush(QColor("#ffd158"))
        painter.drawRoundedRect(QRectF(108, 298, 34, 40), 14, 14)
        painter.drawRoundedRect(QRectF(158, 298, 34, 40), 14, 14)

        painter.setPen(QPen(QColor("#c95d0f"), 2))
        painter.drawLine(QPoint(150, 272), QPoint(150, 306))
        painter.drawArc(QRectF(183, 268, 22, 24), 210 * 16, 125 * 16)

        strap_pen = QPen(QColor("#d7d979"), 10, Qt.SolidLine, Qt.RoundCap)
        painter.setPen(strap_pen)
        painter.drawLine(QPoint(79, 199), QPoint(217, 274))

        painter.setPen(QPen(QColor("#a0ad56"), 2))
        painter.setBrush(QColor("#a7b86a"))
        painter.drawRoundedRect(QRectF(195, 263, 27, 24), 8, 8)

        self._draw_bag(painter)

    def _draw_bag(self, painter: QPainter) -> None:
        painter.setPen(QPen(QColor("#e6c251"), 2))
        painter.setBrush(QColor("#fff27d"))
        painter.drawEllipse(QRectF(58, 250, 70, 61))

        painter.setBrush(QColor("#fff8f0"))
        painter.drawEllipse(QRectF(67, 268, 26, 25))

        painter.setBrush(QColor("#1d1b18"))
        painter.setPen(Qt.NoPen)
        painter.drawEllipse(QRectF(71, 263, 8, 10))
        painter.drawEllipse(QRectF(105, 263, 8, 10))

        painter.setBrush(QColor("#df6f75"))
        painter.drawRoundedRect(QRectF(87, 279, 18, 10), 5, 5)

        painter.setBrush(QColor("#f9eade"))
        for x, y in [(62, 290), (83, 307), (117, 292)]:
            painter.drawEllipse(QRectF(x, y, 6, 6))

    def _draw_front_arm(self, painter: QPainter) -> None:
        wave = math.sin(self.frame / 3.4) * 7 if self.mode == "wave" else 0
        yellow = QColor("#ffd45a")

        painter.setPen(QPen(yellow, 21, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        painter.drawLine(QPoint(216, 204), QPoint(236, int(162 + wave)))

        painter.setPen(QPen(QColor("#e99e2a"), 2))
        painter.setBrush(yellow)
        painter.drawEllipse(QRectF(224, 146 + wave, 34, 33))

        finger_pen = QPen(yellow, 11, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin)
        painter.setPen(finger_pen)
        painter.drawLine(QPoint(237, int(150 + wave)), QPoint(231, int(119 + wave)))
        painter.drawLine(QPoint(248, int(151 + wave)), QPoint(263, int(124 + wave)))
        painter.drawLine(QPoint(231, int(167 + wave)), QPoint(216, int(158 + wave)))

        painter.setPen(QPen(QColor("#e99e2a"), 2, Qt.SolidLine, Qt.RoundCap))
        painter.drawArc(QRectF(229, 149 + wave, 24, 27), 210 * 16, 90 * 16)

    def _draw_bubble(self, painter: QPainter) -> None:
        """绘制内容自适应、文字居中且尾巴无拼接线的气泡。"""

        if not self.message or time.monotonic() > self.message_until:
            return

        window_scale = self._window_scale()
        ui_scale = max(1.0, min(1.42, 0.72 + window_scale * 0.55))

        font = QFont(self.speech_font_family)
        base_font_size = 15 if len(self.message) <= 10 else 14
        font_size = max(14, min(23, round(base_font_size * ui_scale)))
        font.setPixelSize(font_size)
        font.setWeight(QFont.Bold)

        side_margin = max(6.0, 8.0 * ui_scale)
        available_width = max(80.0, self.width() - side_margin * 2.0)
        single_line = "\n" not in self.message and len(self.message) <= 10
        horizontal_padding = (9.0 if single_line else 16.0) * ui_scale
        metrics = QFontMetrics(font)
        if single_line:
            # 小尺寸桌宠优先保持短句单行，最低字号仍保证可读性。
            while (
                font_size > 11
                and metrics.horizontalAdvance(self.message) + horizontal_padding * 2.0
                > available_width
            ):
                font_size -= 1
                font.setPixelSize(font_size)
                metrics = QFontMetrics(font)
        text_width = metrics.horizontalAdvance(self.message)
        bubble_width = min(
            available_width,
            max(82.0 * ui_scale, text_width + horizontal_padding * 2.0),
        )
        bubble_height = (35.0 if single_line else 42.0) * ui_scale
        tail_height = 8.0 * ui_scale
        gap = max(3.0, min(8.0, 2.6 + window_scale * 2.4))
        visible_pet_top = self.visible_pet_top_logical * window_scale
        bubble_top = max(
            2.0,
            visible_pet_top - bubble_height - tail_height - gap,
        )
        rect = QRectF(
            (self.width() - bubble_width) / 2.0,
            bubble_top,
            bubble_width,
            bubble_height,
        )
        tail_x = rect.center().x() + min(22.0 * ui_scale, rect.width() * 0.18)
        radius = 10.0 * ui_scale
        tail_half_width = 7.0 * ui_scale
        tail_tip_y = rect.bottom() + tail_height

        # 主体和尾巴使用同一条闭合路径，避免两个图形叠加产生横线。
        bubble_path = QPainterPath()
        bubble_path.moveTo(rect.left() + radius, rect.top())
        bubble_path.lineTo(rect.right() - radius, rect.top())
        bubble_path.quadTo(rect.right(), rect.top(), rect.right(), rect.top() + radius)
        bubble_path.lineTo(rect.right(), rect.bottom() - radius)
        bubble_path.quadTo(rect.right(), rect.bottom(), rect.right() - radius, rect.bottom())
        bubble_path.lineTo(tail_x + tail_half_width, rect.bottom())
        bubble_path.lineTo(tail_x, tail_tip_y)
        bubble_path.lineTo(tail_x - tail_half_width, rect.bottom())
        bubble_path.lineTo(rect.left() + radius, rect.bottom())
        bubble_path.quadTo(rect.left(), rect.bottom(), rect.left(), rect.bottom() - radius)
        bubble_path.lineTo(rect.left(), rect.top() + radius)
        bubble_path.quadTo(rect.left(), rect.top(), rect.left() + radius, rect.top())
        bubble_path.closeSubpath()

        painter.save()
        painter.save()
        painter.translate(0, 1.5 * ui_scale)
        painter.setPen(Qt.NoPen)
        painter.setBrush(QColor(55, 43, 34, 28))
        painter.drawPath(bubble_path)
        painter.restore()

        painter.setPen(QPen(QColor(65, 54, 42, 42), 1.2 * ui_scale))
        painter.setBrush(QColor(255, 255, 255, 242))
        painter.drawPath(bubble_path)

        painter.setPen(QColor("#3f3328"))
        painter.setFont(font)
        text_padding = 8.0 * ui_scale
        painter.drawText(
            rect.adjusted(text_padding, 0, -text_padding, 0),
            Qt.AlignCenter | (Qt.TextSingleLine if single_line else Qt.TextWordWrap),
            self.message,
        )
        painter.restore()


def create_tray_icon() -> QIcon:
    """在没有外部图标依赖的情况下绘制一个托盘图标。"""

    pixmap = QPixmap(64, 64)
    pixmap.fill(Qt.transparent)

    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.Antialiasing, True)
    painter.setPen(Qt.NoPen)
    painter.setBrush(QColor("#ffd45a"))
    painter.drawEllipse(QRectF(8, 10, 48, 48))
    painter.setBrush(QColor("#ff9410"))
    painter.drawEllipse(QRectF(13, 27, 38, 24))
    painter.setBrush(QColor("#171717"))
    painter.drawEllipse(QRectF(21, 23, 7, 9))
    painter.drawEllipse(QRectF(38, 23, 7, 9))
    painter.setBrush(QColor("#ff9c18"))
    painter.drawEllipse(QRectF(24, 4, 18, 12))
    painter.end()

    return QIcon(pixmap)


def create_tray(app: QApplication, window: PetWindow) -> Optional[QSystemTrayIcon]:
    """创建系统托盘及快捷动作；系统无托盘时返回 None。"""

    if not QSystemTrayIcon.isSystemTrayAvailable():
        return None

    tray = QSystemTrayIcon(create_tray_icon(), app)
    tray.setToolTip("CodexWindow Pet")

    menu = QMenu()

    show_action = QAction("显示/隐藏", menu)
    show_action.triggered.connect(lambda: window.hide() if window.isVisible() else window.show())
    menu.addAction(show_action)

    wave_action = QAction("挥挥手", menu)
    wave_action.triggered.connect(window.wave)
    menu.addAction(wave_action)

    jump_action = QAction("跳一下", menu)
    jump_action.triggered.connect(window.jump)
    menu.addAction(jump_action)

    walk_action = QAction("散步一下", menu)
    walk_action.triggered.connect(window.walk_around)
    menu.addAction(walk_action)

    follow_action = QAction("跟随鼠标", menu)
    follow_action.setCheckable(True)
    follow_action.setChecked(window.follow_cursor_enabled)
    follow_action.triggered.connect(window.toggle_follow_cursor)
    menu.addAction(follow_action)

    menu.addSeparator()

    quit_action = QAction("退出", menu)
    quit_action.triggered.connect(app.quit)
    menu.addAction(quit_action)

    tray.setContextMenu(menu)
    tray.activated.connect(lambda reason: window.wave() if reason == QSystemTrayIcon.Trigger else None)
    tray.show()
    return tray


def main(argv=None) -> int:
    """配置高 DPI 支持，创建窗口和托盘并进入 Qt 事件循环。"""

    argv = sys.argv if argv is None else argv
    QApplication.setAttribute(Qt.AA_EnableHighDpiScaling, True)
    QApplication.setAttribute(Qt.AA_UseHighDpiPixmaps, True)

    app = QApplication(argv)
    app.setApplicationName("CodexWindow Pet")
    app.setQuitOnLastWindowClosed(False)

    window = PetWindow()
    window.show()
    tray = create_tray(app, window)
    app.tray_icon = tray
    app.pet_window = window

    return app.exec_()


if __name__ == "__main__":
    raise SystemExit(main())
