"""用户生成角色发现与重新切换测试。"""

import json
import tempfile
import unittest
from pathlib import Path

from codex_pet.main import PetWindow


class UserPetTests(unittest.TestCase):
    """切回内置角色后，用户素材包仍应出现在角色菜单中。"""

    def test_discover_user_pet_packs_reads_display_name_and_skips_invalid_pack(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            valid = root / "pet-yier"
            action_root = valid / "sprites" / "actions"
            run_root = action_root / "run-cycle-v4"
            run_root.mkdir(parents=True)
            for path in (
                valid / "sprites" / "cute-pet.png",
                action_root / "idle-v1.png",
                action_root / "jump-v1.png",
                action_root / "land-v1.png",
            ):
                path.write_bytes(b"png")
            for index in range(1, 13):
                (run_root / f"run-{index:02d}.png").write_bytes(b"png")
            (valid / "manifest.json").write_text(
                json.dumps({"display_name": "一二"}, ensure_ascii=False),
                encoding="utf-8",
            )
            (root / "broken-pack").mkdir()

            packs = PetWindow._discover_user_pet_packs(root)

            self.assertEqual(packs, [(valid.resolve(), "一二")])

    def test_only_direct_children_of_user_pet_root_are_deletable(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "pets"
            direct_pack = root / "pet-yier"
            nested_pack = direct_pack / "nested"
            outside_pack = Path(tmp) / "outside"
            nested_pack.mkdir(parents=True)
            outside_pack.mkdir()

            self.assertTrue(PetWindow._is_managed_user_pet_pack(direct_pack, root))
            self.assertFalse(PetWindow._is_managed_user_pet_pack(nested_pack, root))
            self.assertFalse(PetWindow._is_managed_user_pet_pack(outside_pack, root))


if __name__ == "__main__":
    unittest.main()
