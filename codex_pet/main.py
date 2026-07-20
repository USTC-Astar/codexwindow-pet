"""Qt implementation for CodexWindow Pet."""

from dataclasses import dataclass
import math
import random
import sys
import time
from pathlib import Path
from typing import List, Optional, Tuple

from PyQt5.QtCore import QPoint, QRectF, QTimer, Qt
from PyQt5.QtGui import (
    QColor,
    QCursor,
    QFont,
    QIcon,
    QLinearGradient,
    QPainter,
    QPainterPath,
    QPen,
    QPixmap,
    QPolygonF,
    QRadialGradient,
)
from PyQt5.QtWidgets import (
    QAction,
    QApplication,
    QMenu,
    QSystemTrayIcon,
    QWidget,
)

from .config import DEFAULT_CONFIG_PATH, MAX_SCALE, MIN_SCALE, PetConfig, load_config, save_config


BASE_WIDTH = 280
BASE_HEIGHT = 360
FRAME_MS = 16
DRAG_CATCHUP_FACTOR = 0.72
DRAG_MIN_STEP = 18.0
WALK_CATCHUP_FACTOR = 0.36
WALK_MIN_STEP = 6.5

MESSAGES = [
    "开工",
    "我在",
    "休息一下",
    "先跑测试",
    "提交要清爽",
    "点我挥手",
]


@dataclass
class Particle:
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
    def __init__(self, config_path: Path = DEFAULT_CONFIG_PATH):
        super().__init__()
        self.config_path = config_path
        self.config = load_config(config_path)

        self.frame = 0
        self.mode = "idle"
        self.mode_started_at = time.monotonic()
        self.mode_until = 0.0
        self.message = ""
        self.message_until = 0.0
        self.next_thought_at = time.monotonic() + random.uniform(7.0, 14.0)
        self.blink_frames = 0
        self.next_blink_frame = random.randint(80, 170)
        self.drag_offset = QPoint()
        self.dragging = False
        self.drag_started = False
        self.press_global_pos = QPoint()
        self.walk_target_pos = None
        self.walk_direction = 1
        self.walk_intensity = 0.0
        self.follow_cursor_enabled = self.config.follow_cursor
        self.last_follow_update = 0.0
        self.particles: List[Particle] = []
        self.sprite_pixmap = self._load_sprite()

        self.setWindowTitle("CodexWindow Pet")
        self.setMouseTracking(True)
        self.setWindowOpacity(self.config.opacity)
        self.setAttribute(Qt.WA_TranslucentBackground, True)
        self._apply_window_flags(show_after=False)
        self._resize_to_scale()
        self._restore_position()

        self.timer = QTimer(self)
        self.timer.timeout.connect(self._tick)
        self.timer.start(FRAME_MS)

    def _apply_window_flags(self, show_after: bool = True) -> None:
        flags = Qt.FramelessWindowHint | Qt.Tool
        if self.config.always_on_top:
            flags |= Qt.WindowStaysOnTopHint
        self.setWindowFlags(flags)
        if show_after:
            self.show()

    def _resize_to_scale(self) -> None:
        self.config.scale = max(MIN_SCALE, min(MAX_SCALE, self.config.scale))
        self.setFixedSize(
            int(BASE_WIDTH * self.config.scale),
            int(BASE_HEIGHT * self.config.scale),
        )

    def _load_sprite(self) -> QPixmap:
        if getattr(sys, "frozen", False) and hasattr(sys, "_MEIPASS"):
            asset_root = Path(sys._MEIPASS) / "assets"
        else:
            asset_root = Path(__file__).resolve().parent.parent / "assets"
        sprite_path = asset_root / "sprites" / "cute-pet.png"
        pixmap = QPixmap(str(sprite_path))
        return pixmap if not pixmap.isNull() else QPixmap()

    def _restore_position(self) -> None:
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
        pos = self.pos()
        self.config.x = pos.x()
        self.config.y = pos.y()
        save_config(self.config, self.config_path)

    def _tick(self) -> None:
        self.frame += 1
        now = time.monotonic()
        self._update_follow_cursor(now)
        self._update_walk_motion()
        self._update_particles()

        if self.frame >= self.next_blink_frame:
            self.blink_frames = 5
            self.next_blink_frame = self.frame + random.randint(90, 190)
        elif self.blink_frames > 0:
            self.blink_frames -= 1

        if self.mode != "idle" and now > self.mode_until and not self.walk_target_pos:
            self._set_mode("idle", 0.0)

        if now > self.next_thought_at and self.mode == "idle":
            self.say(random.choice(MESSAGES), seconds=3.0)
            self.next_thought_at = now + random.uniform(9.0, 18.0)

        self.update()

    def say(self, text: str, seconds: float = 3.5) -> None:
        self.message = text
        self.message_until = time.monotonic() + seconds
        self.update()

    def _set_mode(self, mode: str, seconds: float) -> None:
        self.mode = mode
        self.mode_started_at = time.monotonic()
        self.mode_until = self.mode_started_at + seconds

    def wave(self) -> None:
        self._set_mode("wave", 2.4)
        self._spawn_particles("sparkle", 7, 218, 95)
        self.say("嗨，我在", seconds=2.2)

    def sleep(self) -> None:
        self.walk_target_pos = None
        self._set_mode("sleep", 6.0)
        self._spawn_particles("bubble", 5, 210, 70)
        self.say("打个盹", seconds=2.2)

    def dance(self) -> None:
        self._set_mode("dance", 3.2)
        self._spawn_particles("star", 12, 145, 110)
        self.say("提交前摇一摇", seconds=2.4)

    def poke(self) -> None:
        self._set_mode("poke", 0.7)
        self._spawn_particles("heart", 6, 150, 85)
        self.say(random.choice(["嘿嘿", "摸摸头", "充电成功"]), seconds=1.4)

    def jump(self) -> None:
        self._set_mode("jump", 1.05)
        self._spawn_particles("sparkle", 10, 150, 250)
        self.say("起飞", seconds=1.2)

    def shy(self) -> None:
        self._set_mode("shy", 2.2)
        self._spawn_particles("heart", 12, 150, 120)
        self.say("贴贴", seconds=1.8)

    def spin(self) -> None:
        self._set_mode("spin", 1.45)
        self._spawn_particles("star", 14, 150, 160)
        self.say("转圈圈", seconds=1.2)

    def feed(self) -> None:
        self._set_mode("feed", 2.0)
        self._spawn_particles("snack", 8, 112, 242)
        self.say(random.choice(["好吃", "谢谢投喂", "能量 +1"]), seconds=1.8)

    def walk_around(self) -> None:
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

        target_x = max(rect.left() + margin, min(max_x, current.x() + direction * random.randint(90, 180)))
        target_y = max(rect.top() + margin, min(max_y, current.y() + random.randint(-28, 28)))
        self._start_walk_to(QPoint(target_x, target_y), "散步")

    def toggle_follow_cursor(self) -> None:
        self.follow_cursor_enabled = not self.follow_cursor_enabled
        self.config.follow_cursor = self.follow_cursor_enabled
        save_config(self.config, self.config_path)
        if self.follow_cursor_enabled:
            self._set_mode("curious", 1.0)
            self.say("我跟着你", seconds=1.8)
        else:
            self.walk_target_pos = None
            self.say("我待在这里", seconds=1.8)

    def reset_position(self) -> None:
        self.config.x = None
        self.config.y = None
        self.walk_target_pos = None
        self._restore_position()
        self._persist_position()

    def set_scale(self, scale: float) -> None:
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

    def paintEvent(self, _event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing, True)
        painter.scale(self.width() / BASE_WIDTH, self.height() / BASE_HEIGHT)
        self._draw_pet(painter)
        self._draw_particles(painter)
        self._draw_bubble(painter)

    def mousePressEvent(self, event) -> None:
        if event.button() == Qt.LeftButton:
            self.dragging = True
            self.drag_started = False
            self.press_global_pos = QPoint(event.globalPos())
            self.drag_offset = event.globalPos() - self.frameGeometry().topLeft()
            event.accept()
            return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event) -> None:
        if self.dragging and event.buttons() & Qt.LeftButton:
            if (event.globalPos() - self.press_global_pos).manhattanLength() > 4:
                self.drag_started = True
            self._start_walk_to(event.globalPos() - self.drag_offset, seconds=0.0)
            self._update_walk_motion()
            event.accept()
            return
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event) -> None:
        if event.button() == Qt.LeftButton and self.dragging:
            self.dragging = False
            if not self.drag_started:
                self.walk_target_pos = None
                self.poke()
                self._persist_position()
            elif self.walk_target_pos is None:
                self._persist_position()
            else:
                self.mode_until = time.monotonic() + 0.8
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
        menu = QMenu(self)

        wave_action = menu.addAction("挥挥手")
        wave_action.triggered.connect(self.wave)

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

        top_action = menu.addAction("窗口置顶")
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

    def _start_walk_to(self, target: QPoint, text: str = "", seconds: float = 1.5) -> None:
        self.walk_target_pos = self._clamp_window_pos(QPoint(target))
        self._set_mode("drag_walk", 0.4)
        if text and seconds > 0:
            self.say(text, seconds=seconds)

    def _clamp_window_pos(self, point: QPoint) -> QPoint:
        screen = QApplication.primaryScreen()
        if not screen:
            return point

        rect = screen.availableGeometry()
        margin = 6
        x = max(rect.left() + margin, min(point.x(), rect.right() - self.width() - margin))
        y = max(rect.top() + margin, min(point.y(), rect.bottom() - self.height() - margin))
        return QPoint(x, y)

    def _update_follow_cursor(self, now: float) -> None:
        if not self.follow_cursor_enabled or self.dragging or self.mode == "sleep":
            return
        if now - self.last_follow_update < 0.24:
            return

        cursor = QCursor.pos()
        center = self.frameGeometry().center()
        distance = math.hypot(cursor.x() - center.x(), cursor.y() - center.y())
        if distance < 140:
            return

        target = QPoint(cursor.x() - self.width() // 2, cursor.y() - self.height() // 2)
        self._start_walk_to(target, seconds=0.0)
        self.last_follow_update = now

    def _update_walk_motion(self) -> None:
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
            self.walk_intensity = 0.0
            if not self.dragging:
                self._persist_position()
            return

        catchup = DRAG_CATCHUP_FACTOR if self.dragging else WALK_CATCHUP_FACTOR
        min_step = DRAG_MIN_STEP if self.dragging else WALK_MIN_STEP
        step = min(distance, max(min_step, distance * catchup))
        next_x = current.x() + dx / distance * step
        next_y = current.y() + dy / distance * step
        self.move(round(next_x), round(next_y))

        if abs(dx) > 2:
            self.walk_direction = 1 if dx > 0 else -1
        self.walk_intensity = min(1.0, max(0.22, distance / 120.0))
        self.mode = "drag_walk"
        self.mode_until = time.monotonic() + 0.25
        if self.frame % 10 == 0:
            self._spawn_particles("dust", 1, 150 - self.walk_direction * 42, 292)

    def _update_particles(self) -> None:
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
        bob = 0.0
        if self.mode == "dance":
            bob = math.sin(self.frame / 2.6) * 8
        elif self.mode == "jump":
            bob = -abs(math.sin(self._mode_progress() * math.pi)) * 46
        elif self.mode == "sleep":
            bob = math.sin(self.frame / 42.0) * 2
        else:
            bob = math.sin(self.frame / 24.0) * 4

        painter.save()
        painter.translate(0, 8 + bob)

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
        target = QRectF(18, 22, BASE_WIDTH - 36, BASE_HEIGHT - 42)
        if self.mode == "dance":
            painter.translate(math.sin(self.frame / 3.2) * 5, 0)
            painter.rotate(math.sin(self.frame / 4.0) * 2.2)
        elif self.mode == "drag_walk":
            step = math.sin(self.frame / 1.8) * self.walk_intensity
            painter.translate(BASE_WIDTH / 2, BASE_HEIGHT / 2)
            if self.walk_direction < 0:
                painter.scale(-1, 1)
            painter.rotate(step * 2.6)
            painter.translate(-BASE_WIDTH / 2, -BASE_HEIGHT / 2 + abs(step) * 3.5)
        elif self.mode == "wave":
            painter.translate(math.sin(self.frame / 5.0) * 2.5, 0)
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
            center = target.center()
            painter.translate(center.x(), center.y())
            painter.rotate(self._mode_progress() * 360.0)
            painter.translate(-center.x(), -center.y())
        elif self.mode == "feed":
            center = target.center()
            pulse = math.sin(self._mode_progress() * math.pi * 2)
            painter.translate(center.x(), center.y())
            painter.scale(1.0 + 0.025 * pulse, 1.0 + 0.025 * pulse)
            painter.translate(-center.x(), -center.y())
        elif self.mode == "sleep":
            target = QRectF(24, 28, BASE_WIDTH - 48, BASE_HEIGHT - 54)

        painter.setPen(Qt.NoPen)
        painter.setBrush(QColor(95, 74, 44, 42))
        painter.drawEllipse(QRectF(68, 318, 144, 22))
        if self.mode == "drag_walk":
            puff_alpha = int(26 + 40 * self.walk_intensity)
            painter.setBrush(QColor(255, 234, 174, puff_alpha))
            puff_offset = math.sin(self.frame / 2.2) * 8
            painter.drawEllipse(QRectF(82 + puff_offset, 318, 22, 9))
            painter.drawEllipse(QRectF(180 - puff_offset, 320, 24, 8))
        painter.drawPixmap(target, self.sprite_pixmap, QRectF(self.sprite_pixmap.rect()))

    def _mode_progress(self) -> float:
        now = time.monotonic()
        duration = max(0.001, self.mode_until - self.mode_started_at)
        return max(0.0, min(1.0, (now - self.mode_started_at) / duration))

    def _draw_particles(self, painter: QPainter) -> None:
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
        if not self.message or time.monotonic() > self.message_until:
            return

        rect = QRectF(34, 4, 232, 46)
        tail = QPolygonF([QPoint(204, 50), QPoint(222, 50), QPoint(213, 66)])

        painter.save()
        painter.setPen(QPen(QColor(65, 54, 42, 42), 2))
        painter.setBrush(QColor(255, 255, 255, 232))
        painter.drawRoundedRect(rect, 14, 14)
        painter.drawPolygon(tail)

        painter.setPen(QColor("#3f3328"))
        painter.setFont(QFont("Sans Serif", 10))
        painter.drawText(rect.adjusted(12, 5, -12, -5), Qt.AlignCenter | Qt.TextWordWrap, self.message)
        painter.restore()


def create_tray_icon() -> QIcon:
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
