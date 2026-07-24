"""把一张普通图片转换为 CodexWindow Pet 可加载的角色素材包。"""

from collections import deque
from dataclasses import dataclass
from datetime import datetime, timezone
import hashlib
import json
import math
from pathlib import Path
import re
from typing import Callable, Dict, Iterable, List, Optional, Sequence, Tuple
import unicodedata

import cv2
import numpy as np
from PIL import Image, ImageChops, ImageFilter, ImageOps


CANVAS_SIZE = 512
CHARACTER_MAX_WIDTH = 420
CHARACTER_MAX_HEIGHT = 420
BASELINE = 474
RUN_FRAME_COUNT = 16
ACTION_FRAME_COUNT = 12
INTERACTION_ACTIONS = (
    "wave",
    "sleep",
    "dance",
    "poke",
    "curious",
    "shy",
    "spin",
    "feed",
)
USER_PET_ROOT = Path.home() / ".local" / "share" / "codexwindow-pet" / "pets"


@dataclass(frozen=True)
class PetBuildResult:
    """一次角色素材生成的输出信息。"""

    pack_root: Path
    display_name: str
    background_removed: bool
    segmentation_method: str
    frame_count: int = RUN_FRAME_COUNT
    notice: str = ""


# AI 动作图按 4 x 4 排列。索引必须与图生图提示词中的阅读顺序一致。
AI_ACTION_CELL_INDEX = {
    "idle": 0,
    "wave_a": 1,
    "wave_b": 2,
    "victory": 3,
    "yawn": 4,
    "sleep": 5,
    "dance_left": 6,
    "dance_right": 7,
    "curious": 8,
    "shy": 9,
    "feed": 10,
    "poke": 11,
    "jump": 12,
    "drop": 13,
    "land": 14,
    "celebrate": 15,
}


def safe_pack_name(name: str) -> str:
    """将显示名称转换为稳定且适合文件夹使用的短名称。"""

    normalized = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode("ascii")
    slug = re.sub(r"[^a-zA-Z0-9]+", "-", normalized).strip("-").lower()
    if slug:
        return slug[:48]
    digest = hashlib.sha1(name.encode("utf-8")).hexdigest()[:10]
    return f"pet-{digest}"


def _average_patch(image: Image.Image, x0: int, y0: int, size: int = 8) -> Tuple[int, int, int]:
    """计算角落小区域的平均颜色，比单个像素更能抵抗压缩噪点。"""

    width, height = image.size
    x1 = min(width, x0 + size)
    y1 = min(height, y0 + size)
    pixels = list(image.crop((x0, y0, x1, y1)).getdata())
    if not pixels:
        return (255, 255, 255)
    count = len(pixels)
    return tuple(sum(pixel[index] for pixel in pixels) // count for index in range(3))


def _corner_colors(image: Image.Image) -> Tuple[Tuple[int, int, int], ...]:
    width, height = image.size
    size = max(2, min(12, min(width, height) // 16))
    return (
        _average_patch(image, 0, 0, size),
        _average_patch(image, max(0, width - size), 0, size),
        _average_patch(image, 0, max(0, height - size), size),
        _average_patch(image, max(0, width - size), max(0, height - size), size),
    )


def _is_background_color(
    pixel: Tuple[int, int, int, int],
    references: Iterable[Tuple[int, int, int]],
    threshold_squared: int,
) -> bool:
    if pixel[3] == 0:
        return True
    red, green, blue = pixel[:3]
    return any(
        (red - ref_red) ** 2 + (green - ref_green) ** 2 + (blue - ref_blue) ** 2
        <= threshold_squared
        for ref_red, ref_green, ref_blue in references
    )


def _has_uniform_edge_background(image: Image.Image) -> bool:
    """判断图片四周是否属于同一类纯色背景。"""

    rgb = image.convert("RGB")
    if max(rgb.size) > 640:
        rgb.thumbnail((640, 640), Image.Resampling.BILINEAR)
    pixels = np.asarray(rgb, dtype=np.int16)
    height, width = pixels.shape[:2]
    band = max(2, round(min(width, height) * 0.025))
    border = np.concatenate(
        (
            pixels[:band].reshape(-1, 3),
            pixels[-band:].reshape(-1, 3),
            pixels[band:-band, :band].reshape(-1, 3),
            pixels[band:-band, -band:].reshape(-1, 3),
        ),
        axis=0,
    )
    reference = np.median(border, axis=0)
    distances = np.sqrt(np.sum((border - reference) ** 2, axis=1))
    # JPEG 压缩和轻微投影会制造少量离群点，因此同时看覆盖率和 90 分位。
    return bool(np.mean(distances <= 34.0) >= 0.82 and np.percentile(distances, 90) <= 48.0)


def _decontaminate_edge_color(
    rgba: Image.Image,
    background_color: Tuple[int, int, int],
) -> Image.Image:
    """从半透明边缘中反算背景混色，减少白底图片抠出后的浅色光边。"""

    values = np.asarray(rgba, dtype=np.float32).copy()
    alpha = values[..., 3:4] / 255.0
    fringe = (alpha[..., 0] > 0.04) & (alpha[..., 0] < 0.98)
    if not np.any(fringe):
        return rgba
    safe_alpha = np.maximum(alpha, 0.08)
    background = np.asarray(background_color, dtype=np.float32).reshape(1, 1, 3)
    recovered = (values[..., :3] - background * (1.0 - alpha)) / safe_alpha
    values[..., :3][fringe] = np.clip(recovered, 0, 255)[fringe]
    return Image.fromarray(np.uint8(np.clip(values, 0, 255)), mode="RGBA")


def remove_edge_background(image: Image.Image, threshold: int = 54) -> Tuple[Image.Image, bool]:
    """移除与四角颜色接近且和图片边缘连通的背景。

    只从图片四周向内进行洪泛搜索，因此角色内部独立存在的相似颜色不会被
    直接删除。最后对遮罩做轻微羽化，减少 JPG 边缘留下的锯齿和色边。
    """

    rgba = image.convert("RGBA")
    alpha = rgba.getchannel("A")
    alpha_min, alpha_max = alpha.getextrema()
    if alpha_min < 245 and alpha_max > 0:
        return rgba, False

    width, height = rgba.size
    pixels = rgba.load()
    references = _corner_colors(rgba)
    threshold_squared = threshold * threshold
    visited = bytearray(width * height)
    background = bytearray(width * height)
    queue = deque()

    def try_enqueue(x: int, y: int) -> None:
        index = y * width + x
        if visited[index]:
            return
        visited[index] = 1
        if _is_background_color(pixels[x, y], references, threshold_squared):
            background[index] = 255
            queue.append((x, y))

    for x in range(width):
        try_enqueue(x, 0)
        try_enqueue(x, height - 1)
    for y in range(height):
        try_enqueue(0, y)
        try_enqueue(width - 1, y)

    while queue:
        x, y = queue.popleft()
        if x > 0:
            try_enqueue(x - 1, y)
        if x + 1 < width:
            try_enqueue(x + 1, y)
        if y > 0:
            try_enqueue(x, y - 1)
        if y + 1 < height:
            try_enqueue(x, y + 1)

    removed_pixels = sum(1 for value in background if value)
    if removed_pixels < max(16, width * height // 200):
        return rgba, False

    mask = Image.frombytes("L", (width, height), bytes(background))
    softened_mask = mask.filter(ImageFilter.GaussianBlur(radius=0.8))
    foreground_mask = ImageOps.invert(softened_mask)
    rgba.putalpha(ImageChops.multiply(alpha, foreground_mask))
    references_array = np.asarray(references, dtype=np.float32)
    background_color = tuple(np.uint8(np.median(references_array, axis=0)))
    return _decontaminate_edge_color(rgba, background_color), True


def remove_complex_background(image: Image.Image) -> Tuple[Image.Image, bool]:
    """使用 GrabCut 提取画面中最大的中心主体。

    该路径用于草地、室内和照片等复杂背景。独立文字和装饰通常会形成较小
    连通区域，因此只保留最大的前景连通主体，再通过平滑遮罩减少锯齿。
    """

    rgba = image.convert("RGBA")
    alpha = rgba.getchannel("A")
    alpha_min, alpha_max = alpha.getextrema()
    if alpha_min < 245 and alpha_max > 0:
        return rgba, False

    rgb = np.asarray(rgba.convert("RGB"))
    bgr = cv2.cvtColor(rgb, cv2.COLOR_RGB2BGR)
    height, width = bgr.shape[:2]
    inset_x = max(2, round(width * 0.035))
    inset_y = max(2, round(height * 0.035))
    rect = (
        inset_x,
        inset_y,
        max(2, width - inset_x * 2),
        max(2, height - inset_y * 2),
    )

    mask = np.zeros((height, width), np.uint8)
    background_model = np.zeros((1, 65), np.float64)
    foreground_model = np.zeros((1, 65), np.float64)
    try:
        cv2.grabCut(
            bgr,
            mask,
            rect,
            background_model,
            foreground_model,
            8,
            cv2.GC_INIT_WITH_RECT,
        )
    except cv2.error:
        return rgba, False

    foreground = np.where(
        (mask == cv2.GC_FGD) | (mask == cv2.GC_PR_FGD),
        255,
        0,
    ).astype(np.uint8)
    component_count, labels, stats, _centroids = cv2.connectedComponentsWithStats(
        foreground,
        connectivity=8,
    )
    if component_count <= 1:
        return rgba, False

    largest_label = 1 + int(np.argmax(stats[1:, cv2.CC_STAT_AREA]))
    foreground = np.where(labels == largest_label, 255, 0).astype(np.uint8)
    foreground_ratio = float(np.count_nonzero(foreground)) / float(width * height)
    if not 0.04 <= foreground_ratio <= 0.88:
        return rgba, False

    kernel = np.ones((3, 3), np.uint8)
    foreground = cv2.morphologyEx(foreground, cv2.MORPH_CLOSE, kernel, iterations=1)
    foreground = cv2.medianBlur(foreground, 3)
    softened_alpha = cv2.GaussianBlur(foreground, (0, 0), sigmaX=1.1)

    result = rgba.copy()
    result.putalpha(Image.fromarray(softened_alpha, mode="L"))
    return result, True


def _load_character(
    source_path: Path,
    remove_background: bool,
) -> Tuple[Image.Image, bool, str]:
    """读取、纠正方向、限制处理尺寸并裁出角色有效区域。"""

    with Image.open(source_path) as source:
        image = ImageOps.exif_transpose(source).convert("RGBA")

    if max(image.size) > 1400:
        image.thumbnail((1400, 1400), Image.Resampling.LANCZOS)

    background_removed = False
    segmentation_method = "alpha"
    if remove_background:
        alpha_min, alpha_max = image.getchannel("A").getextrema()
        if alpha_min >= 245 or alpha_max == 0:
            if _has_uniform_edge_background(image):
                image, background_removed = remove_edge_background(image)
                segmentation_method = "edge-connected-uniform" if background_removed else "none"
            else:
                complex_result, complex_removed = remove_complex_background(image)
                if complex_removed:
                    image = complex_result
                    background_removed = True
                    segmentation_method = "grabcut-largest-subject"
                else:
                    image, background_removed = remove_edge_background(image)
                    segmentation_method = "edge-connected" if background_removed else "none"

    alpha_bbox = image.getchannel("A").getbbox()
    if not alpha_bbox:
        raise ValueError("图片中没有可见角色，请选择包含清晰主体的图片。")

    character = image.crop(alpha_bbox)
    scale = min(
        CHARACTER_MAX_WIDTH / max(1, character.width),
        CHARACTER_MAX_HEIGHT / max(1, character.height),
    )
    size = (
        max(1, round(character.width * scale)),
        max(1, round(character.height * scale)),
    )
    return (
        character.resize(size, Image.Resampling.LANCZOS),
        background_removed,
        segmentation_method,
    )


def _deform_lower_body(character: Image.Image, stride: float) -> Image.Image:
    """用羽化遮罩让左右下半部反向摆动，形成交替步态。

    变形从角色高度约 66% 处逐渐增强，髋部附近位移为零，因此不会出现明显
    的横向拼接线。对于没有清晰双腿的角色，位移幅度仍足够克制。
    """

    border = 18
    padded = ImageOps.expand(character, border=border, fill=(0, 0, 0, 0))
    alpha = np.asarray(padded.getchannel("A"), dtype=np.float32) / 255.0
    height, width = alpha.shape
    split_y = int(height * 0.66)
    blend_height = max(8, int(height * 0.18))
    center_x = width / 2.0
    center_blend = max(6.0, width * 0.08)

    y_grid, x_grid = np.mgrid[0:height, 0:width]
    vertical = np.clip((y_grid - split_y) / blend_height, 0.0, 1.0)
    left_weight = np.clip((center_x + center_blend - x_grid) / (center_blend * 2.0), 0.0, 1.0)
    right_weight = 1.0 - left_weight

    left_alpha = Image.fromarray(
        np.uint8(np.clip(alpha * vertical * left_weight * 255.0, 0, 255)),
        mode="L",
    )
    right_alpha = Image.fromarray(
        np.uint8(np.clip(alpha * vertical * right_weight * 255.0, 0, 255)),
        mode="L",
    )
    body_alpha = Image.fromarray(
        np.uint8(np.clip(alpha * (1.0 - vertical) * 255.0, 0, 255)),
        mode="L",
    )

    body = padded.copy()
    body.putalpha(body_alpha)
    left_leg = padded.copy()
    left_leg.putalpha(left_alpha)
    right_leg = padded.copy()
    right_leg.putalpha(right_alpha)

    travel = round(stride * max(4.0, width * 0.020))
    lift = round(abs(stride) * max(2.0, height * 0.010))
    pivot_y = split_y + blend_height // 5
    left_leg = left_leg.rotate(
        -stride * 3.2,
        resample=Image.Resampling.BICUBIC,
        center=(round(center_x * 0.72), pivot_y),
        translate=(travel, -lift if stride > 0 else 0),
    )
    right_leg = right_leg.rotate(
        stride * 3.2,
        resample=Image.Resampling.BICUBIC,
        center=(round(center_x * 1.28), pivot_y),
        translate=(-travel, -lift if stride < 0 else 0),
    )

    result = Image.new("RGBA", padded.size, (0, 0, 0, 0))
    if stride >= 0:
        result.alpha_composite(right_leg)
        result.alpha_composite(left_leg)
    else:
        result.alpha_composite(left_leg)
        result.alpha_composite(right_leg)
    result.alpha_composite(body)
    bbox = result.getchannel("A").getbbox()
    return result.crop(bbox) if bbox else character


def _compose_frame(
    character: Image.Image,
    scale_x: float = 1.0,
    scale_y: float = 1.0,
    rotation: float = 0.0,
    offset_x: int = 0,
    baseline: int = BASELINE,
) -> Image.Image:
    """在统一透明画布上进行完整角色变换，避免肢体拼接边缘。"""

    transformed = character.resize(
        (
            max(1, round(character.width * scale_x)),
            max(1, round(character.height * scale_y)),
        ),
        Image.Resampling.LANCZOS,
    )
    if rotation:
        transformed = transformed.rotate(
            rotation,
            resample=Image.Resampling.BICUBIC,
            expand=True,
        )

    canvas = Image.new("RGBA", (CANVAS_SIZE, CANVAS_SIZE), (0, 0, 0, 0))
    left = (CANVAS_SIZE - transformed.width) // 2 + offset_x
    top = baseline - transformed.height
    canvas.alpha_composite(transformed, (left, top))
    return canvas


def _run_frame(character: Image.Image, index: int) -> Image.Image:
    """生成单图模式的一个跑步关键帧。

    单张参考图无法推断被遮挡肢体，因此这里不凭空绘制新腿，而是对现有下半
    部进行羽化摆动，并叠加前倾、压缩、横移和腾空，保证循环连续。
    """

    phase = math.tau * index / RUN_FRAME_COUNT
    stride = math.sin(phase)
    compression = math.cos(phase * 2.0)
    deformed = _deform_lower_body(character, stride)
    scale_x = 1.0 + compression * 0.026
    scale_y = 1.0 - compression * 0.021
    rotation = -2.8 - stride * 1.2
    offset_x = round(stride * 6.0)
    baseline = BASELINE - round(abs(stride) * 9.0)
    return _compose_frame(deformed, scale_x, scale_y, rotation, offset_x, baseline)


def _remove_chroma_background(image: Image.Image) -> Image.Image:
    """移除 AI 精灵表的绿色幕布，并保留抗锯齿边缘。"""

    rgba = image.convert("RGBA")
    rgb = np.asarray(rgba, dtype=np.float32)[..., :3]
    height, width, _channels = rgb.shape
    border = max(2, min(height, width) // 40)
    border_pixels = np.concatenate(
        (
            rgb[:border].reshape(-1, 3),
            rgb[-border:].reshape(-1, 3),
            rgb[:, :border].reshape(-1, 3),
            rgb[:, -border:].reshape(-1, 3),
        ),
        axis=0,
    )
    key = np.median(border_pixels, axis=0)
    distance = np.linalg.norm(rgb - key, axis=2)
    green_dominance = rgb[..., 1] - np.maximum(rgb[..., 0], rgb[..., 2])
    keyed = np.maximum(distance, np.clip(48.0 - green_dominance, 0.0, 255.0))
    alpha = np.uint8(np.clip((keyed - 14.0) / 78.0 * 255.0, 0.0, 255.0))

    # 只保留最大的主体，避免格子角落残留背景噪声。
    binary = np.uint8(alpha > 36) * 255
    count, labels, stats, _centroids = cv2.connectedComponentsWithStats(binary, 8)
    if count > 1:
        largest = 1 + int(np.argmax(stats[1:, cv2.CC_STAT_AREA]))
        keep = np.uint8(labels == largest) * 255
        keep = cv2.dilate(keep, np.ones((3, 3), np.uint8), iterations=1)
        alpha = cv2.bitwise_and(alpha, keep)
    alpha = cv2.GaussianBlur(alpha, (0, 0), sigmaX=0.7)

    result = np.asarray(rgba, dtype=np.uint8).copy()
    # 对半透明边缘做轻量去绿，减少桌面上出现绿色轮廓。
    fringe = alpha < 245
    result[..., 1][fringe] = np.minimum(
        result[..., 1][fringe],
        np.maximum(result[..., 0][fringe], result[..., 2][fringe]) + 10,
    )
    result[..., 3] = alpha
    return Image.fromarray(result, mode="RGBA")


def extract_sprite_sheet(
    sheet_path: Path,
    columns: int,
    rows: int,
) -> List[Image.Image]:
    """按规则网格切分 AI 精灵表，并把每格角色标准化到透明画布。"""

    with Image.open(sheet_path) as source:
        sheet = ImageOps.exif_transpose(source).convert("RGBA")
    cell_width = sheet.width / columns
    cell_height = sheet.height / rows
    cells = []
    for row in range(rows):
        for column in range(columns):
            bounds = (
                round(column * cell_width),
                round(row * cell_height),
                round((column + 1) * cell_width),
                round((row + 1) * cell_height),
            )
            cutout = _remove_chroma_background(sheet.crop(bounds))
            alpha_bbox = cutout.getchannel("A").getbbox()
            if not alpha_bbox:
                raise ValueError(f"图生图精灵表第 {len(cells) + 1} 格没有识别到角色。")
            character = cutout.crop(alpha_bbox)
            scale = min(
                CHARACTER_MAX_WIDTH / max(1, character.width),
                CHARACTER_MAX_HEIGHT / max(1, character.height),
            )
            if scale < 1.0:
                character = character.resize(
                    (round(character.width * scale), round(character.height * scale)),
                    Image.Resampling.LANCZOS,
                )
            cells.append(_compose_frame(character))
    return cells


def _animate_ai_pose(
    pose: Image.Image,
    action: str,
    frame_index: int,
    frame_count: int = ACTION_FRAME_COUNT,
) -> Image.Image:
    """围绕 AI 关键姿势补充轻量中间运动，让静态关键图形成连续动作。"""

    phase = math.tau * frame_index / frame_count
    alpha_bbox = pose.getchannel("A").getbbox()
    character = pose.crop(alpha_bbox) if alpha_bbox else pose
    scale_x = 1.0
    scale_y = 1.0
    rotation = 0.0
    offset_x = 0
    baseline = BASELINE

    if action == "wave":
        rotation = math.sin(phase) * 1.5
        offset_x = round(math.sin(phase) * 2.0)
    elif action == "sleep":
        scale_x = 1.0 + math.sin(phase) * 0.012
        scale_y = 1.0 - math.sin(phase) * 0.009
    elif action == "dance":
        rotation = math.sin(phase) * 3.2
        offset_x = round(math.sin(phase) * 5.0)
        baseline -= round(abs(math.sin(phase)) * 7.0)
    elif action == "poke":
        pulse = max(0.0, math.sin(phase))
        scale_x = 1.0 + pulse * 0.035
        scale_y = 1.0 - pulse * 0.025
    elif action == "curious":
        rotation = math.sin(phase) * 1.8
    elif action == "shy":
        rotation = -2.0 + math.sin(phase) * 1.4
        scale_x = scale_y = 0.985 + math.sin(phase) * 0.01
    elif action == "spin":
        # 水平收窄、镜像、再展开，比旋转一张平面卡片更像角色转身。
        scale_x = max(0.16, abs(math.cos(phase)))
        if math.cos(phase) < 0:
            character = ImageOps.mirror(character)
        baseline -= round(abs(math.sin(phase)) * 3.0)
    elif action == "feed":
        chew = math.sin(phase * 2.0)
        scale_x = 1.0 + chew * 0.012
        scale_y = 1.0 - chew * 0.012

    return _compose_frame(character, scale_x, scale_y, rotation, offset_x, baseline)


def _write_action_cycle(
    action_root: Path,
    action: str,
    poses: Sequence[Image.Image],
) -> None:
    """写入动作首帧和固定长度多帧目录。"""

    cycle_root = action_root / f"{action}-cycle"
    cycle_root.mkdir(parents=True, exist_ok=True)
    for old_frame in cycle_root.glob("frame-*.png"):
        old_frame.unlink()

    for index in range(ACTION_FRAME_COUNT):
        pose = poses[index % len(poses)]
        frame = _animate_ai_pose(pose, action, index)
        frame.save(cycle_root / f"frame-{index + 1:02d}.png")
        if index == 0:
            frame.save(action_root / f"{action}-v1.png")


def apply_ai_sprite_sheets(
    pack_root: Path,
    action_sheet_path: Path,
    run_sheet_path: Optional[Path] = None,
    model: str = "gpt-image-2",
) -> None:
    """用图生图精灵表覆盖本地占位动作，生成真正改变姿势的素材包。"""

    pack_root = Path(pack_root)
    sprite_root = pack_root / "sprites"
    action_root = sprite_root / "actions"
    run_root = action_root / "run-cycle-v4"
    action_root.mkdir(parents=True, exist_ok=True)
    run_root.mkdir(parents=True, exist_ok=True)

    cells = extract_sprite_sheet(action_sheet_path, 4, 4)
    if len(cells) != 16:
        raise ValueError("动作精灵表必须包含 4 x 4 共 16 个姿势。")

    key = {name: cells[index] for name, index in AI_ACTION_CELL_INDEX.items()}
    unique_pose_count = len({cell.tobytes() for cell in cells})
    if unique_pose_count < 12:
        raise ValueError("图生图动作表重复姿势过多，请重新生成动作素材。")
    idle_values = np.asarray(key["idle"], dtype=np.int16)
    for pose_name in ("victory", "jump", "drop", "land"):
        pose_values = np.asarray(key[pose_name], dtype=np.int16)
        mean_difference = float(np.mean(np.abs(pose_values - idle_values)))
        if mean_difference < 2.5:
            raise ValueError(f"图生图的 {pose_name} 姿势与待机图过于相似，请重新生成。")

    key["idle"].save(sprite_root / "cute-pet.png")
    key["idle"].save(action_root / "idle-v1.png")
    key["jump"].save(action_root / "jump-v1.png")
    key["land"].save(action_root / "land-v1.png")
    key["drop"].save(action_root / "drop-v1.png")
    key["victory"].save(action_root / "victory-v1.png")

    action_poses = {
        "wave": (key["wave_a"], key["wave_a"], key["wave_b"], key["wave_b"]),
        "sleep": (key["yawn"], key["yawn"], key["sleep"], key["sleep"], key["sleep"], key["sleep"]),
        "dance": (
            key["dance_left"],
            key["dance_left"],
            key["celebrate"],
            key["dance_right"],
            key["dance_right"],
            key["celebrate"],
        ),
        "poke": (key["poke"],),
        "curious": (key["curious"],),
        "shy": (key["shy"],),
        "spin": (key["dance_left"],),
        "feed": (key["feed"],),
    }
    for action, poses in action_poses.items():
        _write_action_cycle(action_root, action, poses)

    if run_sheet_path is not None:
        run_cells = extract_sprite_sheet(run_sheet_path, 4, 4)
        if len(run_cells) != RUN_FRAME_COUNT:
            raise ValueError("跑步精灵表必须包含 4 x 4 共 16 帧。")
        for old_frame in run_root.glob("run-*.png"):
            old_frame.unlink()
        for index, frame in enumerate(run_cells, start=1):
            frame.save(run_root / f"run-{index:02d}.png")
        run_cells[0].save(action_root / "run-v1.png")

    manifest_path = pack_root / "manifest.json"
    manifest = {}
    if manifest_path.is_file():
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    manifest.update(
        {
            "generator": "image-to-image-v1",
            "image_model": model,
            "run_frame_count": len(list(run_root.glob("run-*.png"))),
            "action_frame_count": ACTION_FRAME_COUNT,
            "ai_action_pose_count": len(cells),
            "ai_unique_pose_count": unique_pose_count,
            "semantic_pose_assets": ["victory", "jump", "drop", "land"],
            "interaction_actions": list(INTERACTION_ACTIONS),
        }
    )
    manifest_path.write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )


def apply_turn_sprite_sheet(pack_root: Path, turn_sheet_path: Path) -> None:
    """将八方向角色图整理成十六帧真实 3D 转身序列。"""

    pack_root = Path(pack_root)
    action_root = pack_root / "sprites" / "actions"
    cycle_root = action_root / "spin-cycle"
    cycle_root.mkdir(parents=True, exist_ok=True)
    views = extract_sprite_sheet(turn_sheet_path, 4, 2)
    if len(views) != 8:
        raise ValueError("转身精灵表必须包含 4 x 2 共 8 个方向。")

    for old_frame in cycle_root.glob("frame-*.png"):
        old_frame.unlink()

    frames = []
    for index, current in enumerate(views):
        following = views[(index + 1) % len(views)]
        frames.append(current)
        # 相邻视角的半程帧只承担短暂过渡，使八方向切换更连贯。
        frames.append(Image.blend(current, following, 0.5))
    for index, frame in enumerate(frames, start=1):
        frame.save(cycle_root / f"frame-{index:02d}.png")
    frames[0].save(action_root / "spin-v1.png")

    manifest_path = pack_root / "manifest.json"
    if manifest_path.is_file():
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        manifest["spin_frame_count"] = len(frames)
        manifest["spin_views"] = 8
        manifest_path.write_text(
            json.dumps(manifest, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )


def complete_pet_pack_actions(pack_root: Path) -> None:
    """把旧素材包的单帧动作补成当前运行时需要的完整动作结构。"""

    pack_root = Path(pack_root)
    action_root = pack_root / "sprites" / "actions"
    idle_path = action_root / "idle-v1.png"
    if not idle_path.is_file():
        raise FileNotFoundError(f"素材包缺少待机图片：{idle_path}")

    for action in INTERACTION_ACTIONS:
        pose_path = action_root / f"{action}-v1.png"
        if not pose_path.is_file():
            pose_path = idle_path
        with Image.open(pose_path) as source:
            pose = source.convert("RGBA")
        _write_action_cycle(action_root, action, (pose,))

    land_path = action_root / "land-v1.png"
    if land_path.is_file() and not (action_root / "drop-v1.png").is_file():
        with Image.open(land_path) as source:
            source.convert("RGBA").save(action_root / "drop-v1.png")
    wave_path = action_root / "wave-v1.png"
    if wave_path.is_file() and not (action_root / "victory-v1.png").is_file():
        with Image.open(wave_path) as source:
            source.convert("RGBA").save(action_root / "victory-v1.png")

    manifest_path = pack_root / "manifest.json"
    manifest = {}
    if manifest_path.is_file():
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    manifest["action_frame_count"] = ACTION_FRAME_COUNT
    manifest["interaction_actions"] = list(INTERACTION_ACTIONS)
    manifest_path.write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )


def generate_pet_pack(
    source_path: Path,
    output_root: Path = USER_PET_ROOT,
    display_name: str = "",
    remove_background: bool = True,
) -> PetBuildResult:
    """从单张图片生成可直接被桌宠加载的完整素材目录。"""

    source_path = Path(source_path).expanduser().resolve()
    if not source_path.is_file():
        raise FileNotFoundError(f"找不到图片：{source_path}")

    display_name = display_name.strip() or source_path.stem
    pack_root = Path(output_root).expanduser() / safe_pack_name(display_name)
    sprite_root = pack_root / "sprites"
    action_root = sprite_root / "actions"
    run_root = action_root / "run-cycle-v4"
    source_root = pack_root / "sources"
    run_root.mkdir(parents=True, exist_ok=True)
    source_root.mkdir(parents=True, exist_ok=True)

    # 保存标准化参考图，便于以后重新生成动作或迁移素材包。
    with Image.open(source_path) as source:
        reference = ImageOps.exif_transpose(source).convert("RGBA")
    reference.thumbnail((1536, 1536), Image.Resampling.LANCZOS)
    reference.save(source_root / "reference.png", optimize=True)

    character, background_removed, segmentation_method = _load_character(
        source_path,
        remove_background,
    )
    idle = _compose_frame(character)
    jump_character = _deform_lower_body(character, 0.75)
    jump = _compose_frame(
        jump_character,
        scale_x=0.92,
        scale_y=1.085,
        rotation=2.0,
        offset_x=4,
        baseline=426,
    )
    land = _compose_frame(character, scale_x=1.10, scale_y=0.885, baseline=BASELINE + 3)

    # 每种互动都输出独立图片，使运行时不再让所有动作共用待机帧。
    interaction_frames = {
        "wave": _compose_frame(
            _deform_lower_body(character, -0.35),
            scale_x=0.98,
            scale_y=1.025,
            rotation=-4.5,
            offset_x=-5,
            baseline=468,
        ),
        "sleep": _compose_frame(
            character,
            scale_x=0.94,
            scale_y=0.76,
            rotation=82.0,
            baseline=470,
        ),
        "dance": _compose_frame(
            _deform_lower_body(character, 0.95),
            scale_x=0.96,
            scale_y=1.06,
            rotation=-6.0,
            offset_x=-6,
            baseline=462,
        ),
        "poke": _compose_frame(
            character,
            scale_x=1.09,
            scale_y=0.91,
            baseline=BASELINE + 2,
        ),
        "curious": _compose_frame(
            character,
            scale_x=1.015,
            scale_y=1.04,
            rotation=-2.8,
            offset_x=-3,
            baseline=470,
        ),
        "shy": _compose_frame(
            character,
            scale_x=0.93,
            scale_y=0.97,
            rotation=4.5,
            offset_x=4,
            baseline=474,
        ),
        "spin": _compose_frame(
            ImageOps.mirror(character),
            scale_x=0.96,
            scale_y=1.02,
            rotation=-3.0,
            baseline=468,
        ),
        "feed": _compose_frame(
            character,
            scale_x=1.035,
            scale_y=0.965,
            rotation=1.8,
            offset_x=3,
            baseline=474,
        ),
    }

    idle.save(sprite_root / "cute-pet.png")
    idle.save(action_root / "idle-v1.png")
    jump.save(action_root / "jump-v1.png")
    land.save(action_root / "land-v1.png")
    land.save(action_root / "drop-v1.png")
    for action_name, action_frame in interaction_frames.items():
        _write_action_cycle(action_root, action_name, (action_frame,))
    interaction_frames["wave"].save(action_root / "victory-v1.png")

    first_run = None
    for index in range(RUN_FRAME_COUNT):
        frame = _run_frame(character, index)
        frame.save(run_root / f"run-{index + 1:02d}.png")
        if first_run is None:
            first_run = frame
    if first_run is not None:
        first_run.save(action_root / "run-v1.png")

    manifest = {
        "format_version": 1,
        "display_name": display_name,
        "source_file": source_path.name,
        "created_at": datetime.now(timezone.utc).isoformat(),
        "generator": "single-image-procedural-v4",
        "background_removed": background_removed,
        "segmentation_method": segmentation_method,
        "run_frame_count": RUN_FRAME_COUNT,
        "action_frame_count": ACTION_FRAME_COUNT,
        "interaction_actions": list(INTERACTION_ACTIONS),
        "canvas_size": [CANVAS_SIZE, CANVAS_SIZE],
        "reference_source": "sources/reference.png",
    }
    (pack_root / "manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )

    return PetBuildResult(
        pack_root,
        display_name,
        background_removed,
        segmentation_method,
    )
