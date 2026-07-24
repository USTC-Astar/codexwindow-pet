"""当前启用的跑步动画素材完整性测试。"""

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


if __name__ == "__main__":
    unittest.main()
