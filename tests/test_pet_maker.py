"""单图角色工坊的素材生成测试。"""

import json
import tempfile
import unittest
from pathlib import Path

from PIL import Image, ImageDraw

from codex_pet.pet_maker import (
    ACTION_FRAME_COUNT,
    INTERACTION_ACTIONS,
    RUN_FRAME_COUNT,
    apply_ai_sprite_sheets,
    apply_turn_sprite_sheet,
    generate_pet_pack,
    remove_edge_background,
    safe_pack_name,
)


class PetMakerTests(unittest.TestCase):
    """验证普通背景图片可以转换成完整透明角色素材包。"""

    def test_safe_pack_name_supports_non_ascii_names(self):
        self.assertEqual(safe_pack_name("My Cute Pet"), "my-cute-pet")
        self.assertTrue(safe_pack_name("桌宠一号").startswith("pet-"))

    def test_uniform_white_background_preserves_enclosed_white_character(self):
        source = Image.new("RGB", (320, 320), "white")
        draw = ImageDraw.Draw(source)
        draw.ellipse((54, 34, 266, 278), fill="white", outline=(72, 38, 29), width=12)
        draw.ellipse((105, 122, 126, 143), fill=(72, 38, 29))
        draw.ellipse((194, 122, 215, 143), fill=(72, 38, 29))

        result, removed = remove_edge_background(source)

        alpha = result.getchannel("A")
        self.assertTrue(removed)
        self.assertEqual(alpha.getpixel((0, 0)), 0)
        self.assertGreater(alpha.getpixel((160, 160)), 245)

    def test_generate_pet_pack_from_single_image(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            source_path = root / "橘子角色.png"
            source = Image.new("RGB", (360, 360), "white")
            draw = ImageDraw.Draw(source)
            draw.ellipse((80, 36, 280, 300), fill=(255, 198, 58))
            draw.ellipse((125, 115, 150, 145), fill=(30, 30, 30))
            draw.ellipse((210, 115, 235, 145), fill=(30, 30, 30))
            source.save(source_path)

            result = generate_pet_pack(source_path, output_root=root / "packs")

            self.assertTrue(result.background_removed)
            self.assertEqual(result.frame_count, RUN_FRAME_COUNT)
            sprite_root = result.pack_root / "sprites"
            run_root = sprite_root / "actions" / "run-cycle-v4"
            run_frames = sorted(run_root.glob("run-*.png"))
            self.assertEqual(len(run_frames), RUN_FRAME_COUNT)

            required = [
                sprite_root / "cute-pet.png",
                sprite_root / "actions" / "idle-v1.png",
                sprite_root / "actions" / "run-v1.png",
                sprite_root / "actions" / "jump-v1.png",
                sprite_root / "actions" / "land-v1.png",
            ]
            required.extend(
                sprite_root / "actions" / f"{action_name}-v1.png"
                for action_name in INTERACTION_ACTIONS
            )
            self.assertTrue(all(path.is_file() for path in required))
            self.assertTrue((result.pack_root / "sources" / "reference.png").is_file())
            for action_name in INTERACTION_ACTIONS:
                cycle_frames = sorted(
                    (sprite_root / "actions" / f"{action_name}-cycle").glob("frame-*.png")
                )
                self.assertEqual(len(cycle_frames), ACTION_FRAME_COUNT)

            action_images = [Image.open(path).convert("RGBA") for path in required]
            try:
                self.assertTrue(all(image.size == (512, 512) for image in action_images))
                self.assertGreater(len({image.tobytes() for image in action_images}), 8)
            finally:
                for image in action_images:
                    image.close()

            generated = [Image.open(path).convert("RGBA") for path in run_frames]
            try:
                self.assertTrue(all(image.size == (512, 512) for image in generated))
                self.assertTrue(all(image.getpixel((0, 0))[3] == 0 for image in generated))
                self.assertGreater(len({image.tobytes() for image in generated}), 6)
            finally:
                for image in generated:
                    image.close()

            manifest = json.loads((result.pack_root / "manifest.json").read_text(encoding="utf-8"))
            self.assertEqual(manifest["run_frame_count"], RUN_FRAME_COUNT)
            self.assertEqual(manifest["generator"], "single-image-procedural-v4")
            self.assertEqual(manifest["action_frame_count"], ACTION_FRAME_COUNT)
            self.assertEqual(manifest["interaction_actions"], list(INTERACTION_ACTIONS))
            self.assertIn(
                manifest["segmentation_method"],
                {"grabcut-largest-subject", "edge-connected", "edge-connected-uniform"},
            )

    def test_apply_ai_sprite_sheets_creates_semantic_action_cycles(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            source_path = root / "source.png"
            source = Image.new("RGB", (320, 320), "white")
            draw = ImageDraw.Draw(source)
            draw.ellipse((72, 30, 248, 292), fill=(255, 188, 48))
            source.save(source_path)
            result = generate_pet_pack(source_path, output_root=root / "packs")

            action_sheet = Image.new("RGB", (800, 800), (0, 255, 0))
            action_draw = ImageDraw.Draw(action_sheet)
            pose_colors = [
                (245, 72, 42),
                (250, 152, 38),
                (244, 214, 44),
                (190, 70, 222),
                (44, 142, 232),
                (36, 92, 204),
                (232, 70, 134),
                (132, 72, 220),
                (36, 174, 174),
                (92, 118, 224),
                (238, 108, 92),
                (180, 92, 52),
                (54, 112, 226),
                (220, 62, 152),
                (116, 72, 214),
                (238, 126, 38),
            ]
            for index in range(16):
                column = index % 4
                row = index // 4
                left = column * 200 + 48 + index % 3
                top = row * 200 + 24 + index % 5
                action_draw.ellipse(
                    (left, top, left + 104, top + 150),
                    fill=pose_colors[index],
                )
                # 每格增加方向不同的“肢体”，模拟真正改变轮廓的语义姿势。
                arm_y = top + 52 + (index % 4) * 8
                if index % 2:
                    action_draw.line(
                        (left + 52, arm_y, left + 128, top + 18 + (index % 3) * 18),
                        fill=pose_colors[index],
                        width=18,
                    )
                else:
                    action_draw.line(
                        (left + 52, arm_y, left - 22, top + 30 + (index % 3) * 18),
                        fill=pose_colors[index],
                        width=18,
                    )
            action_sheet_path = root / "actions.png"
            action_sheet.save(action_sheet_path)

            run_sheet = Image.new("RGB", (800, 800), (0, 255, 0))
            run_draw = ImageDraw.Draw(run_sheet)
            for index in range(16):
                column = index % 4
                row = index // 4
                left = column * 200 + 48 + index % 4
                top = row * 200 + 28
                run_draw.ellipse(
                    (left, top, left + 108, top + 146),
                    fill=(35 + index * 5, 90, 230),
                )
            run_sheet_path = root / "run.png"
            run_sheet.save(run_sheet_path)

            apply_ai_sprite_sheets(
                result.pack_root,
                action_sheet_path,
                run_sheet_path,
                model="test-image-model",
            )

            action_root = result.pack_root / "sprites" / "actions"
            self.assertEqual(
                len(list((action_root / "wave-cycle").glob("frame-*.png"))),
                ACTION_FRAME_COUNT,
            )
            for semantic_pose in ("victory-v1.png", "jump-v1.png", "drop-v1.png", "land-v1.png"):
                self.assertTrue((action_root / semantic_pose).is_file())
            self.assertEqual(
                len(list((action_root / "run-cycle-v4").glob("run-*.png"))),
                RUN_FRAME_COUNT,
            )
            manifest = json.loads((result.pack_root / "manifest.json").read_text(encoding="utf-8"))
            self.assertEqual(manifest["generator"], "image-to-image-v1")
            self.assertEqual(manifest["image_model"], "test-image-model")
            self.assertEqual(manifest["ai_action_pose_count"], 16)

    def test_apply_ai_sprite_sheets_rejects_repeated_action_poses(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            pack_root = root / "pack"
            (pack_root / "sprites" / "actions").mkdir(parents=True)
            (pack_root / "manifest.json").write_text("{}\n", encoding="utf-8")

            # 16 格完全相同意味着模型没有真正生成语义动作，必须拒绝写入角色包。
            action_sheet = Image.new("RGB", (800, 800), (0, 255, 0))
            action_draw = ImageDraw.Draw(action_sheet)
            for index in range(16):
                column = index % 4
                row = index // 4
                left = column * 200 + 48
                top = row * 200 + 24
                action_draw.ellipse(
                    (left, top, left + 104, top + 150),
                    fill=(240, 110, 40),
                )
            action_sheet_path = root / "repeated-actions.png"
            action_sheet.save(action_sheet_path)

            run_sheet_path = root / "run.png"
            action_sheet.save(run_sheet_path)

            with self.assertRaisesRegex(ValueError, "重复姿势过多"):
                apply_ai_sprite_sheets(
                    pack_root,
                    action_sheet_path,
                    run_sheet_path,
                    model="test-image-model",
                )

    def test_apply_turn_sprite_sheet_creates_true_view_sequence(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            pack_root = root / "pack"
            (pack_root / "sprites" / "actions").mkdir(parents=True)
            (pack_root / "manifest.json").write_text("{}\n", encoding="utf-8")

            turn_sheet = Image.new("RGB", (800, 400), (0, 255, 0))
            draw = ImageDraw.Draw(turn_sheet)
            for index in range(8):
                column = index % 4
                row = index // 4
                left = column * 200 + 45 + index * 2
                top = row * 200 + 24
                draw.rounded_rectangle(
                    (left, top, left + 96 + index * 2, top + 150),
                    radius=18,
                    fill=(35 + index * 22, 80 + index * 8, 220 - index * 18),
                )
            turn_sheet_path = root / "turn.png"
            turn_sheet.save(turn_sheet_path)

            apply_turn_sprite_sheet(pack_root, turn_sheet_path)

            spin_root = pack_root / "sprites" / "actions" / "spin-cycle"
            frames = sorted(spin_root.glob("frame-*.png"))
            self.assertEqual(len(frames), 16)
            images = [Image.open(path).convert("RGBA") for path in frames]
            try:
                self.assertTrue(all(image.size == (512, 512) for image in images))
                self.assertGreaterEqual(len({image.tobytes() for image in images}), 8)
            finally:
                for image in images:
                    image.close()

            manifest = json.loads((pack_root / "manifest.json").read_text(encoding="utf-8"))
            self.assertEqual(manifest["spin_frame_count"], 16)
            self.assertEqual(manifest["spin_views"], 8)


if __name__ == "__main__":
    unittest.main()
