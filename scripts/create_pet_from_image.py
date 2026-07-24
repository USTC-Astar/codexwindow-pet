#!/usr/bin/env python3
"""命令行版角色工坊：从一张图片生成桌宠素材包。"""

import argparse
from pathlib import Path
import sys


PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from codex_pet.image_to_image import generate_ai_pet_pack, load_image_api_key
from codex_pet.pet_maker import USER_PET_ROOT, generate_pet_pack


def main() -> int:
    parser = argparse.ArgumentParser(description="从一张图片生成 CodexWindow Pet 角色素材包。")
    parser.add_argument("image", type=Path, help="PNG、JPG、WEBP 等 Pillow 支持的图片")
    parser.add_argument("--name", default="", help="角色显示名称，默认使用图片文件名")
    parser.add_argument(
        "--output-root",
        type=Path,
        default=USER_PET_ROOT,
        help=f"素材包保存目录，默认：{USER_PET_ROOT}",
    )
    parser.add_argument(
        "--keep-background",
        action="store_true",
        help="不执行边缘背景自动清理",
    )
    parser.add_argument(
        "--ai",
        action="store_true",
        help="调用图生图服务生成真实动作姿势和 16 帧跑步动画",
    )
    args = parser.parse_args()

    if args.ai:
        result = generate_ai_pet_pack(
            args.image,
            load_image_api_key(),
            display_name=args.name,
            output_root=args.output_root,
            remove_background=not args.keep_background,
            progress=lambda percent, text: print(f"[{percent:3d}%] {text}"),
        )
    else:
        result = generate_pet_pack(
            args.image,
            output_root=args.output_root,
            display_name=args.name,
            remove_background=not args.keep_background,
        )
    print(f"角色素材包已生成：{result.pack_root}")
    print(f"显示名称：{result.display_name}")
    print(f"自动移除背景：{'是' if result.background_removed else '否'}")
    print(f"跑步帧数：{result.frame_count}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
