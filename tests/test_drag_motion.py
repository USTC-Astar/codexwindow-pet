"""拖拽方向和动作打断规则测试。"""

import unittest

from PyQt5.QtCore import QPoint

from codex_pet.main import drag_motion_intent


class DragMotionTests(unittest.TestCase):
    """横向拖动必须能立即从蹲下或跳跃切换为跑步。"""

    def test_clear_horizontal_motion_switches_to_run(self):
        self.assertEqual(drag_motion_intent(QPoint(8, 1)), "run")
        self.assertEqual(drag_motion_intent(QPoint(-9, -2)), "run")

    def test_vertical_motion_keeps_jump_and_drop_actions(self):
        self.assertEqual(drag_motion_intent(QPoint(1, -8)), "jump")
        self.assertEqual(drag_motion_intent(QPoint(-2, 9)), "drop")

    def test_small_jitter_does_not_interrupt_held_pose(self):
        self.assertEqual(drag_motion_intent(QPoint(2, 1)), "hold")


if __name__ == "__main__":
    unittest.main()
