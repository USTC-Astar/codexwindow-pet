"""Small JSON config helper for the desktop pet."""

from dataclasses import asdict, dataclass
import json
from pathlib import Path
from typing import Optional


DEFAULT_CONFIG_PATH = Path.home() / ".codexwindow-pet.json"
CONFIG_STYLE_VERSION = 3
DEFAULT_SCALE = 0.62
MIN_SCALE = 0.42
MAX_SCALE = 1.2
MIN_OPACITY = 0.55
MAX_OPACITY = 1.0


@dataclass
class PetConfig:
    x: Optional[int] = None
    y: Optional[int] = None
    scale: float = DEFAULT_SCALE
    opacity: float = 0.98
    always_on_top: bool = True
    follow_cursor: bool = False
    style_version: int = CONFIG_STYLE_VERSION


def clamp(value: float, minimum: float, maximum: float) -> float:
    return max(minimum, min(maximum, value))


def normalize_config(config: PetConfig) -> PetConfig:
    config.scale = round(clamp(float(config.scale), MIN_SCALE, MAX_SCALE), 2)
    config.opacity = round(clamp(float(config.opacity), MIN_OPACITY, MAX_OPACITY), 2)
    config.always_on_top = bool(config.always_on_top)
    config.follow_cursor = bool(config.follow_cursor)
    config.style_version = CONFIG_STYLE_VERSION
    return config


def load_config(path: Path = DEFAULT_CONFIG_PATH) -> PetConfig:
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

    if style_version < CONFIG_STYLE_VERSION and 0.55 <= legacy_scale <= 1.05:
        scale = DEFAULT_SCALE

    config = PetConfig(
        x=raw.get("x"),
        y=raw.get("y"),
        scale=scale,
        opacity=raw.get("opacity", 0.98),
        always_on_top=raw.get("always_on_top", True),
        follow_cursor=raw.get("follow_cursor", False),
        style_version=style_version,
    )
    return normalize_config(config)


def save_config(config: PetConfig, path: Path = DEFAULT_CONFIG_PATH) -> None:
    normalize_config(config)
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = json.dumps(asdict(config), ensure_ascii=False, indent=2)
    tmp_path = path.with_suffix(path.suffix + ".tmp")
    tmp_path.write_text(payload + "\n", encoding="utf-8")
    tmp_path.replace(path)
