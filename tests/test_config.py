"""配置读取、校验、迁移和保存的回归测试。"""

import json
import tempfile
import unittest
from pathlib import Path

from codex_pet.config import (
    DEFAULT_BUILTIN_PET,
    DEFAULT_SCALE,
    MAX_SCALE,
    MIN_OPACITY,
    PetConfig,
    load_config,
    save_config,
)


class ConfigTests(unittest.TestCase):
    """确保异常用户配置不会阻止桌宠启动。"""

    def test_missing_config_returns_defaults(self):
        with tempfile.TemporaryDirectory() as tmp:
            config = load_config(Path(tmp) / "missing.json")

        self.assertEqual(config.scale, DEFAULT_SCALE)
        self.assertTrue(config.always_on_top)
        self.assertEqual(config.builtin_pet, "yier")

    def test_save_and_load_roundtrip(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "pet.json"
            save_config(
                PetConfig(
                    x=10,
                    y=20,
                    scale=1.2,
                    opacity=0.75,
                    always_on_top=False,
                    builtin_pet="cow",
                    pet_pack="/tmp/example-pet",
                ),
                path,
            )
            config = load_config(path)

        self.assertEqual(config.x, 10)
        self.assertEqual(config.y, 20)
        self.assertEqual(config.scale, 1.2)
        self.assertEqual(config.opacity, 0.75)
        self.assertFalse(config.always_on_top)
        self.assertFalse(config.follow_cursor)
        self.assertEqual(config.builtin_pet, "cow")
        self.assertEqual(config.pet_pack, "/tmp/example-pet")

    def test_invalid_values_are_clamped(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "pet.json"
            path.write_text(
                json.dumps({"scale": 999, "opacity": 0.1, "always_on_top": ""}),
                encoding="utf-8",
            )
            config = load_config(path)

        self.assertEqual(config.scale, MAX_SCALE)
        self.assertEqual(config.opacity, MIN_OPACITY)
        self.assertFalse(config.always_on_top)

    def test_unknown_builtin_pet_falls_back_to_default(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "pet.json"
            path.write_text(json.dumps({"builtin_pet": "dragon"}), encoding="utf-8")
            config = load_config(path)

        self.assertEqual(config.builtin_pet, DEFAULT_BUILTIN_PET)

    def test_yier_is_a_supported_builtin_pet(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "pet.json"
            path.write_text(json.dumps({"builtin_pet": "yier"}), encoding="utf-8")
            config = load_config(path)

        self.assertEqual(config.builtin_pet, "yier")

    def test_xiaoxiaoniu_is_a_supported_builtin_pet(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "pet.json"
            path.write_text(json.dumps({"builtin_pet": "xiaoxiaoniu"}), encoding="utf-8")
            config = load_config(path)

        self.assertEqual(config.builtin_pet, "xiaoxiaoniu")

    def test_legacy_large_config_is_migrated_smaller(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "pet.json"
            path.write_text(json.dumps({"scale": 1.0}), encoding="utf-8")
            config = load_config(path)

        self.assertEqual(config.scale, DEFAULT_SCALE)

    def test_broken_style_values_fall_back(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "pet.json"
            path.write_text(json.dumps({"scale": "huge", "style_version": "new"}), encoding="utf-8")
            config = load_config(path)

        self.assertEqual(config.scale, DEFAULT_SCALE)


if __name__ == "__main__":
    unittest.main()
