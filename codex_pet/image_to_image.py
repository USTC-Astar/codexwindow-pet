"""调用图像编辑 API，把单张参考图扩展成完整桌宠动作素材。"""

import base64
import io
import json
import os
from pathlib import Path
import secrets
import shutil
import time
from typing import Callable, Optional, Tuple
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from PIL import Image, ImageOps

from .pet_maker import (
    USER_PET_ROOT,
    PetBuildResult,
    apply_ai_sprite_sheets,
    apply_turn_sprite_sheet,
    generate_pet_pack,
)


IMAGE_API_CONFIG_PATH = Path.home() / ".config" / "codexwindow-pet" / "image-api.json"
DEFAULT_IMAGE_API_URL = "https://api.openai.com/v1/images/edits"
DEFAULT_IMAGE_MODEL = "gpt-image-2"


class ImageToImageError(RuntimeError):
    """图生图请求或结果解析失败。"""


class ImageNetworkError(ImageToImageError):
    """网络、代理或 DNS 暂时无法连接图生图服务。"""


def load_image_api_key() -> str:
    """环境变量优先，其次读取权限受限的本地配置文件。"""

    environment_key = os.environ.get("OPENAI_API_KEY", "").strip()
    if environment_key:
        return environment_key
    try:
        payload = json.loads(IMAGE_API_CONFIG_PATH.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return ""
    return str(payload.get("api_key", "")).strip()


def load_image_api_url() -> str:
    """环境变量优先，其次读取应用内保存的兼容 Images Edit 地址。"""

    environment_url = os.environ.get("CODEX_PET_IMAGE_API_URL", "").strip()
    if environment_url:
        return environment_url
    try:
        payload = json.loads(IMAGE_API_CONFIG_PATH.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return DEFAULT_IMAGE_API_URL
    return str(payload.get("api_url", DEFAULT_IMAGE_API_URL)).strip() or DEFAULT_IMAGE_API_URL


def save_image_api_settings(api_key: str, api_url: str = DEFAULT_IMAGE_API_URL) -> None:
    """保存密钥和接口地址，文件权限限制为当前用户读写。"""

    api_key = api_key.strip()
    api_url = api_url.strip() or DEFAULT_IMAGE_API_URL
    IMAGE_API_CONFIG_PATH.parent.mkdir(parents=True, exist_ok=True)
    if not api_key:
        IMAGE_API_CONFIG_PATH.unlink(missing_ok=True)
        return
    IMAGE_API_CONFIG_PATH.write_text(
        json.dumps(
            {"api_key": api_key, "api_url": api_url},
            ensure_ascii=False,
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )
    IMAGE_API_CONFIG_PATH.chmod(0o600)


def save_image_api_key(api_key: str) -> None:
    """兼容旧调用：仅修改密钥时保留当前接口地址。"""

    save_image_api_settings(api_key, load_image_api_url())


def _reference_png_bytes(source_path: Path) -> bytes:
    """压缩并纠正参考图方向，降低上传耗时且保留主体细节。"""

    with Image.open(source_path) as source:
        image = ImageOps.exif_transpose(source).convert("RGBA")
    image.thumbnail((1536, 1536), Image.Resampling.LANCZOS)
    output = io.BytesIO()
    image.save(output, format="PNG", optimize=True)
    return output.getvalue()


def _multipart_body(fields: dict, image_bytes: bytes) -> Tuple[bytes, str]:
    boundary = f"----CodexWindowPet{secrets.token_hex(12)}"
    chunks = []
    for name, value in fields.items():
        chunks.extend(
            (
                f"--{boundary}\r\n".encode(),
                f'Content-Disposition: form-data; name="{name}"\r\n\r\n'.encode(),
                str(value).encode("utf-8"),
                b"\r\n",
            )
        )
    chunks.extend(
        (
            f"--{boundary}\r\n".encode(),
            b'Content-Disposition: form-data; name="image"; filename="reference.png"\r\n',
            b"Content-Type: image/png\r\n\r\n",
            image_bytes,
            b"\r\n",
            f"--{boundary}--\r\n".encode(),
        )
    )
    return b"".join(chunks), boundary


def _request_image_edit(image_bytes: bytes, prompt: str, api_key: str, model: str) -> bytes:
    """向兼容 OpenAI Images Edit 的端点发起一次图生图请求。"""

    fields = {
        "model": model,
        "prompt": prompt,
        "size": "1024x1024",
        "quality": "medium",
        "output_format": "png",
    }
    body, boundary = _multipart_body(fields, image_bytes)
    endpoint = load_image_api_url()
    request = Request(
        endpoint,
        data=body,
        method="POST",
        headers={
            "Authorization": f"Bearer {api_key}",
            "Content-Type": f"multipart/form-data; boundary={boundary}",
        },
    )
    payload = None
    for attempt in range(3):
        try:
            with urlopen(request, timeout=360) as response:
                payload = json.loads(response.read().decode("utf-8"))
            break
        except HTTPError as error:
            detail = error.read().decode("utf-8", errors="replace")
            try:
                detail = json.loads(detail).get("error", {}).get("message", detail)
            except json.JSONDecodeError:
                pass
            raise ImageToImageError(f"图生图服务返回 {error.code}：{detail}") from error
        except json.JSONDecodeError as error:
            raise ImageToImageError("图生图服务返回了无法解析的数据。") from error
        except (URLError, TimeoutError, OSError) as error:
            if attempt < 2:
                time.sleep(1.2 * (attempt + 1))
                continue
            reason = getattr(error, "reason", error)
            raise ImageNetworkError(
                "当前网络无法连接图生图服务。请检查网络、系统代理或防火墙；"
                "程序将保留本地生成的角色版本。"
                f"\n详细信息：{reason}"
            ) from error

    data = (payload or {}).get("data") or []
    if not data:
        raise ImageToImageError("图生图服务没有返回图片。")
    first = data[0]
    if first.get("b64_json"):
        return base64.b64decode(first["b64_json"])
    if first.get("url"):
        try:
            with urlopen(first["url"], timeout=120) as response:
                return response.read()
        except (URLError, TimeoutError, OSError) as error:
            reason = getattr(error, "reason", error)
            raise ImageNetworkError(f"无法下载图生图结果：{reason}") from error
    raise ImageToImageError("图生图结果缺少 b64_json 或 url。")


def _action_sheet_prompt() -> str:
    return """Use case: identity-preserve
Asset type: desktop pet animation sprite sheet
Primary request: Use the input image as the sole and exact identity reference. Create an exact 4 columns by 4 rows sprite sheet containing sixteen full-body action key poses of this exact same character. This is pose generation, not character redesign.
Panel poses in reading order: 1 neutral idle with arms relaxed; 2 friendly open-palm wave; 3 second open-palm wave tilted outward; 4 clear victory pose with both hands making readable two-finger V signs; 5 sleepy yawn with eyes closed and hand near mouth; 6 curled or lying nap with eyes closed; 7 cheerful dance lean left; 8 cheerful dance lean right; 9 curious head tilt; 10 shy pose with hands near cheeks; 11 eating a tiny cookie; 12 happy head-pat squish pose without an external hand; 13 airborne jump with both feet visibly off the ground; 14 dramatic wide split-leg landing pose; 15 compact balanced landing recovery pose; 16 joyful celebration pose with both arms raised.
Scene/backdrop: perfectly flat bright chroma green #00ff00 in every cell, no floor, shadow, gradient, texture or scenery.
Composition: exact regular 4x4 grid, equal square cells, one centered complete character per cell, ample margin, identical scale and stable baseline where applicable, nothing cropped.
Identity lock: every panel must preserve the input character's exact face shape, eyes, mouth, colors, markings, clothes, accessories, body proportions, line weight, shading and rendering style. Do not add, remove or redesign identity details. Only pose, expression and limb placement may change.
Constraints: every panel must contain a visibly different requested pose; wave uses an open palm and not a V sign; victory uses unmistakable two-finger V signs; sleep visibly closes eyes; jump is airborne; split landing visibly separates both legs; no text, labels, numbers, borders, watermark, extra characters or external hands."""


def _run_sheet_prompt() -> str:
    return """Use case: identity-preserve
Asset type: desktop pet run animation sprite sheet
Primary request: Use the input image as the sole identity reference. Create a seamless exact 4 columns by 4 rows run-cycle sprite sheet with sixteen chronological full-body frames of the same character running toward screen-right.
Motion: a complete locomotion cycle with right-foot contact, passing, left foot forward, airborne, left-foot contact, passing, right foot forward and airborne, followed by smooth in-between poses. Arms swing opposite the legs. Both feet visibly move and alternate. Add subtle forward lean, squash, stretch and vertical bounce.
Scene/backdrop: perfectly flat bright chroma green #00ff00 in every cell, no floor, shadow, gradient, texture or scenery.
Composition: exact regular 4x4 grid, equal square cells, one centered complete character per cell, identical scale and stable baseline, nothing cropped.
Identity lock: preserve the input character's exact face, colors, markings, clothes, accessories, body proportions, line weight, shading and rendering style in all sixteen frames. Do not redesign or simplify the character.
Constraints: genuine chronological pose changes in every frame; both feet similar in size; no static sliding pose, mirrored duplicate-only cycle, text, labels, numbers, borders, watermark, extra characters or external hands."""


def _turn_sheet_prompt() -> str:
    return """Use case: identity-preserve
Asset type: desktop pet 3D turn animation sprite sheet
Primary request: Use the input image as the sole identity reference. Create an exact 4 columns by 2 rows sprite sheet showing one complete 360-degree turn with eight genuinely different body views.
Views in reading order: front; front-right three-quarter; exact right profile; back-right three-quarter; exact back with face hidden; back-left three-quarter; exact left profile; front-left three-quarter. Keep the character upright in a neutral pose; only viewing angle changes.
Scene/backdrop: perfectly flat bright chroma green #00ff00 in every cell, no floor, shadow, gradient, texture or scenery.
Composition: exact regular 4x2 grid, equal square cells, one centered complete character per cell, identical scale and stable feet baseline, nothing cropped.
Constraints: preserve identity, colors, markings, clothes, accessories and proportions; true back and side views with 3D volume, not horizontally squashed front images; no text, labels, numbers, borders, watermark, extra characters or external hands."""


def generate_ai_pet_pack(
    source_path: Path,
    api_key: str,
    display_name: str = "",
    output_root: Path = USER_PET_ROOT,
    remove_background: bool = True,
    progress: Optional[Callable[[int, str], None]] = None,
) -> PetBuildResult:
    """先建立本地回退包，再分阶段生成互动、跑步和八方向转身素材。"""

    source_path = Path(source_path).expanduser().resolve()
    api_key = api_key.strip()
    if not api_key:
        raise ImageToImageError("尚未配置图生图 API 密钥。")
    model = os.environ.get("CODEX_PET_IMAGE_MODEL", DEFAULT_IMAGE_MODEL).strip() or DEFAULT_IMAGE_MODEL

    def report(percent: int, text: str) -> None:
        if progress:
            progress(percent, text)

    report(5, "正在提取角色主体")
    result = generate_pet_pack(
        source_path,
        output_root=output_root,
        display_name=display_name,
        remove_background=remove_background,
    )
    source_bytes = _reference_png_bytes(source_path)
    source_root = result.pack_root / "sources"
    source_root.mkdir(parents=True, exist_ok=True)

    def fallback(network_error: ImageNetworkError, stage: str, notice: str) -> PetBuildResult:
        manifest_path = result.pack_root / "manifest.json"
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        manifest.update(
            {
                "ai_fallback": True,
                "ai_fallback_stage": stage,
                "ai_fallback_reason": str(network_error),
                "image_model": model,
            }
        )
        manifest_path.write_text(
            json.dumps(manifest, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )
        report(100, notice)
        return PetBuildResult(
            result.pack_root,
            result.display_name,
            result.background_removed,
            result.segmentation_method,
            result.frame_count,
            notice,
        )

    try:
        report(20, "正在生成互动动作")
        try:
            action_sheet = _request_image_edit(source_bytes, _action_sheet_prompt(), api_key, model)
        except ImageNetworkError as error:
            return fallback(error, "actions", "网络暂不可用，已创建本地动作版")
        action_sheet_path = source_root / "ai-actions-sheet.png"
        action_sheet_path.write_bytes(action_sheet)
        apply_ai_sprite_sheets(result.pack_root, action_sheet_path, model=model)

        report(48, "正在生成跑步动作")
        try:
            run_sheet = _request_image_edit(source_bytes, _run_sheet_prompt(), api_key, model)
        except ImageNetworkError as error:
            return fallback(error, "run", "互动动作已生成，跑步和转身暂用本地版")
        run_sheet_path = source_root / "ai-run-sheet.png"
        run_sheet_path.write_bytes(run_sheet)
        apply_ai_sprite_sheets(result.pack_root, action_sheet_path, run_sheet_path, model=model)

        report(76, "正在生成立体转身")
        try:
            turn_sheet = _request_image_edit(source_bytes, _turn_sheet_prompt(), api_key, model)
        except ImageNetworkError as error:
            return fallback(error, "turn", "互动和跑步已生成，转身暂用本地版")
        turn_sheet_path = source_root / "ai-turn-sheet.png"
        turn_sheet_path.write_bytes(turn_sheet)

        report(92, "正在整理动画帧")
        apply_turn_sprite_sheet(result.pack_root, turn_sheet_path)
        report(100, "角色动作生成完成")
        return result
    except Exception:
        # 接口错误或动作质量不合格时不保留半成品，避免“我的角色”持续堆积。
        shutil.rmtree(result.pack_root, ignore_errors=True)
        raise
