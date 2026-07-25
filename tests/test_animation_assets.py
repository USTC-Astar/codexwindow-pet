"""当前启用的跑步与互动动画素材完整性测试。"""

import unittest
from pathlib import Path

from PyQt5.QtGui import QImage


class AnimationAssetTests(unittest.TestCase):
    """确保 V4 帧数量、命名顺序和文件内容符合运行要求。"""

    def test_run_cycle_contains_twelve_complete_frames(self):
        frame_root = (
            Path(__file__).resolve().parent.parent
            / "assets"
            / "sprites"
            / "actions"
            / "run-cycle-v4"
        )
        names = [path.name for path in sorted(frame_root.glob("run-*.png"))]
        self.assertEqual(names, [f"run-{index:02d}.png" for index in range(1, 13)])
        # 实际解码图片，避免非空但已损坏的文件通过测试。
        images = [QImage(str(frame_root / name)) for name in names]
        self.assertTrue(all(not image.isNull() for image in images))
        self.assertEqual({(image.width(), image.height()) for image in images}, {(512, 512)})

    def test_interactions_contain_expected_frame_cycles(self):
        action_root = Path(__file__).resolve().parent.parent / "assets" / "sprites" / "actions"
        for action in ("wave", "sleep", "dance", "poke", "curious", "shy", "spin", "feed"):
            frame_root = action_root / f"{action}-cycle"
            names = [path.name for path in sorted(frame_root.glob("frame-*.png"))]
            frame_count = 16 if action == "spin" else 12
            self.assertEqual(
                names,
                [f"frame-{index:02d}.png" for index in range(1, frame_count + 1)],
            )
            images = [QImage(str(frame_root / name)) for name in names]
            self.assertTrue(all(not image.isNull() for image in images))
            self.assertEqual({(image.width(), image.height()) for image in images}, {(512, 512)})
            if action == "spin":
                self.assertGreaterEqual(len({image.bits().asstring(image.byteCount()) for image in images}), 8)

    def test_builtin_cow_and_legacy_xiaojuzi_actions_are_kept(self):
        root = Path(__file__).resolve().parent.parent / "assets"
        cow_actions = root / "pets" / "cow" / "sprites" / "actions"
        self.assertTrue((root / "pets" / "cow" / "sprites" / "cute-pet.png").is_file())
        self.assertEqual(len(list((cow_actions / "run-cycle-v4").glob("run-*.png"))), 16)
        self.assertEqual(len(list((cow_actions / "spin-cycle").glob("frame-*.png"))), 16)
        for name in ("jump-v1.png", "drop-v1.png", "victory-v1.png"):
            image = QImage(str(cow_actions / name))
            self.assertFalse(image.isNull())
            self.assertEqual((image.width(), image.height()), (512, 512))

        orange_actions = root / "sprites" / "actions"
        for name in ("jump-v1.png", "drop-v1.png", "victory-v1.png"):
            image = QImage(str(orange_actions / name))
            self.assertFalse(image.isNull())
            self.assertEqual((image.width(), image.height()), (512, 512))
        legacy_root = root / "sprites" / "legacy"
        self.assertTrue((legacy_root / "xiaojuzi-v-sign-original.png").is_file())
        self.assertTrue((legacy_root / "xiaojuzi-jump-v4-original.png").is_file())
        self.assertTrue((legacy_root / "xiaojuzi-drop-v4-original.png").is_file())

    def test_builtin_xiaoxiaoniu_has_complete_actions(self):
        action_root = (
            Path(__file__).resolve().parent.parent
            / "assets"
            / "pets"
            / "xiaoxiaoniu"
            / "sprites"
            / "actions"
        )
        for name in (
            "idle-v1.png",
            "jump-v1.png",
            "land-v1.png",
            "drop-v1.png",
            "victory-v1.png",
        ):
            image = QImage(str(action_root / name))
            self.assertFalse(image.isNull())
            self.assertEqual((image.width(), image.height()), (512, 512))

        self.assertEqual(len(list((action_root / "run-cycle-v4").glob("run-*.png"))), 16)
        for action in ("wave", "sleep", "dance", "poke", "curious", "shy", "feed"):
            self.assertEqual(
                len(list((action_root / f"{action}-cycle").glob("frame-*.png"))),
                12,
            )
        self.assertEqual(len(list((action_root / "spin-cycle").glob("frame-*.png"))), 16)

    def test_default_yier_has_true_turn_and_bidirectional_run_cycles(self):
        action_root = (
            Path(__file__).resolve().parent.parent
            / "assets"
            / "pets"
            / "yier"
            / "sprites"
            / "actions"
        )
        for name in ("idle-v1.png", "jump-v1.png", "drop-v1.png", "victory-v1.png"):
            image = QImage(str(action_root / name))
            self.assertFalse(image.isNull())
            self.assertEqual((image.width(), image.height()), (512, 512))

        spin_images = [
            QImage(str(path))
            for path in sorted((action_root / "spin-cycle").glob("frame-*.png"))
        ]
        self.assertEqual(len(spin_images), 16)
        self.assertGreaterEqual(
            len({image.bits().asstring(image.byteCount()) for image in spin_images}),
            8,
        )
        for folder in ("run-cycle-right", "run-cycle-left"):
            frames = sorted((action_root / folder).glob("run-*.png"))
            self.assertEqual(len(frames), 8)
            images = [QImage(str(path)) for path in frames]
            self.assertTrue(all(not image.isNull() for image in images))
            self.assertGreaterEqual(
                len({image.bits().asstring(image.byteCount()) for image in images}),
                6,
            )


if __name__ == "__main__":
    unittest.main()
