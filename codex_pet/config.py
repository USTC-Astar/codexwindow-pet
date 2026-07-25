"""桌宠 JSON 配置的读取、校验、迁移与原子保存。"""

from dataclasses import asdict, dataclass
import json
from pathlib import Path
from typing import Optional


# 配置保存在用户主目录，不写入项目文件夹，便于直接分发项目。
DEFAULT_CONFIG_PATH = Path.home() / ".codexwindow-pet.json"
CONFIG_STYLE_VERSION = 4
DEFAULT_BUILTIN_PET = "yier"

# 缩放和透明度都必须限制范围，避免错误配置让窗口不可见或过大。
DEFAULT_SCALE = 0.62
MIN_SCALE = 0.42
MAX_SCALE = 1.65
MIN_OPACITY = 0.55
MAX_OPACITY = 1.0


@dataclass
class PetConfig:
    """需要跨启动保存的用户设置。"""

    x: Optional[int] = None
    y: Optional[int] = None
    scale: float = DEFAULT_SCALE
    opacity: float = 0.98
    always_on_top: bool = True
    follow_cursor: bool = False
    builtin_pet: str = DEFAULT_BUILTIN_PET
    pet_pack: Optional[str] = None
    style_version: int = CONFIG_STYLE_VERSION


def clamp(value: float, minimum: float, maximum: float) -> float:
    """将数值限制在闭区间内。"""

    return max(minimum, min(maximum, value))


def normalize_config(config: PetConfig) -> PetConfig:
    """统一配置类型、精度和范围，并升级到当前样式版本。"""

    config.scale = round(clamp(float(config.scale), MIN_SCALE, MAX_SCALE), 2)
    config.opacity = round(clamp(float(config.opacity), MIN_OPACITY, MAX_OPACITY), 2)
    config.always_on_top = bool(config.always_on_top)
    config.follow_cursor = bool(config.follow_cursor)
    config.builtin_pet = str(config.builtin_pet).strip().lower()
    if config.builtin_pet not in {"yier", "xiaojuzi", "cow", "xiaoxiaoniu"}:
        config.builtin_pet = DEFAULT_BUILTIN_PET
    config.pet_pack = str(config.pet_pack).strip() if config.pet_pack else None
    config.style_version = CONFIG_STYLE_VERSION
    return config


def load_config(path: Path = DEFAULT_CONFIG_PATH) -> PetConfig:
    """读取配置；文件缺失、JSON 损坏或字段非法时安全回退。"""

    if not path.exists():
        return PetConfig()

    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return PetConfig()

    try:
        style_version = int(raw.get("style_version", 1))
    except (TypeError, ValueError):
        style_version = 1

    scale = raw.get("scale", DEFAULT_SCALE)
    try:
        legacy_scale = float(scale)
    except (TypeError, ValueError):
        legacy_scale = DEFAULT_SCALE
        scale = DEFAULT_SCALE

    # 旧版角色尺寸偏大，迁移时恢复当前版本更小的默认比例。
    if style_version < CONFIG_STYLE_VERSION and 0.55 <= legacy_scale <= 1.05:
        scale = DEFAULT_SCALE

    config = PetConfig(
        x=raw.get("x"),
        y=raw.get("y"),
        scale=scale,
        opacity=raw.get("opacity", 0.98),
        always_on_top=raw.get("always_on_top", True),
        follow_cursor=raw.get("follow_cursor", False),
        builtin_pet=raw.get("builtin_pet", DEFAULT_BUILTIN_PET),
        pet_pack=raw.get("pet_pack"),
        style_version=style_version,
    )
    return normalize_config(config)


def save_config(config: PetConfig, path: Path = DEFAULT_CONFIG_PATH) -> None:
    """先写临时文件再原子替换，降低程序中断造成的配置损坏。"""

    normalize_config(config)
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = json.dumps(asdict(config), ensure_ascii=False, indent=2)
    tmp_path = path.with_suffix(path.suffix + ".tmp")
    tmp_path.write_text(payload + "\n", encoding="utf-8")
    tmp_path.replace(path)
