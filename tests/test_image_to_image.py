"""图生图网络重试和本地回退测试。"""

import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from urllib.error import URLError

from PIL import Image

from codex_pet.image_to_image import (
    ImageNetworkError,
    _request_image_edit,
    generate_ai_pet_pack,
)
from codex_pet.pet_maker import PetBuildResult


class ImageToImageTests(unittest.TestCase):
    """网络不可达时仍应产出可切换的本地角色。"""

    @patch("codex_pet.image_to_image.time.sleep")
    @patch("codex_pet.image_to_image.urlopen")
    def test_network_request_retries_three_times(self, mocked_urlopen, mocked_sleep):
        mocked_urlopen.side_effect = URLError(OSError(101, "网络不可达"))

        with self.assertRaises(ImageNetworkError):
            _request_image_edit(b"png", "prompt", "key", "model")

        self.assertEqual(mocked_urlopen.call_count, 3)
        self.assertEqual(mocked_sleep.call_count, 2)

    def test_ai_generation_returns_local_pack_when_network_is_unavailable(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            source_path = root / "source.png"
            Image.new("RGBA", (64, 64), (220, 180, 80, 255)).save(source_path)
            pack_root = root / "pack"
            pack_root.mkdir()
            (pack_root / "manifest.json").write_text(
                json.dumps({"generator": "single-image-procedural-v4"}),
                encoding="utf-8",
            )
            local_result = PetBuildResult(pack_root, "测试角色", True, "alpha")

            with patch(
                "codex_pet.image_to_image.generate_pet_pack",
                return_value=local_result,
            ), patch(
                "codex_pet.image_to_image._request_image_edit",
                side_effect=ImageNetworkError("网络不可达"),
            ):
                result = generate_ai_pet_pack(source_path, "test-key")

            self.assertEqual(result.pack_root, pack_root)
            self.assertIn("本地动作版", result.notice)
            manifest = json.loads((pack_root / "manifest.json").read_text(encoding="utf-8"))
            self.assertTrue(manifest["ai_fallback"])
            self.assertEqual(manifest["ai_fallback_stage"], "actions")

    def test_invalid_ai_actions_remove_incomplete_pet_pack(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            source_path = root / "source.png"
            Image.new("RGBA", (64, 64), (220, 180, 80, 255)).save(source_path)
            pack_root = root / "pack"
            pack_root.mkdir()
            (pack_root / "manifest.json").write_text("{}\n", encoding="utf-8")
            local_result = PetBuildResult(pack_root, "测试角色", True, "alpha")

            with patch(
                "codex_pet.image_to_image.generate_pet_pack",
                return_value=local_result,
            ), patch(
                "codex_pet.image_to_image._request_image_edit",
                return_value=b"invalid-action-sheet",
            ), patch(
                "codex_pet.image_to_image.apply_ai_sprite_sheets",
                side_effect=ValueError("图生图动作表重复姿势过多"),
            ):
                with self.assertRaisesRegex(ValueError, "重复姿势过多"):
                    generate_ai_pet_pack(source_path, "test-key")

            self.assertFalse(pack_root.exists())


if __name__ == "__main__":
    unittest.main()
