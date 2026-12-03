"""不访问网络的插件契约单测。"""
from __future__ import annotations
import importlib.util
import json
import sys
import tempfile
import unittest
from pathlib import Path

BASE = Path(__file__).resolve().parents[1]
SYNC = BASE / "games" / "arknights" / "scripts" / "sync.py"
spec = importlib.util.spec_from_file_location("arknights_sync", SYNC)
module = importlib.util.module_from_spec(spec)
sys.modules["arknights_sync"] = module
spec.loader.exec_module(module)


class ArknightsTests(unittest.TestCase):
    def setUp(self):
        self.skin = {
            "char_003_kalts#1": {
                "skinId": "char_003_kalts#1", "charId": "char_003_kalts",
                "portraitId": "char_003_kalts_1", "displaySkin": {},
            },
            "char_003_kalts@boc#6": {
                "skinId": "char_003_kalts@boc#6", "charId": "char_003_kalts",
                "portraitId": "char_003_kalts_boc#6",
                "displaySkin": {"skinName": "焰", "skinGroupName": "斗争血脉"},
            },
            "char_111_nonexistent@noart#1": {"skinId": "char_111_nonexistent@noart#1", "portraitId": "nonexistent"},
        }
        self.characters = {"char_003_kalts": {"name": "凯尔希", "rarity": "TIER_6"}}
        self.skins = {"char_003_kalts_1b.png", "char_003_kalts_boc#6b.png"}
        self.thumbs = {"char_003_kalts_1.png", "char_003_kalts_boc#6.png"}
        self.dynamic = {"char_003_kalts@boc#6": "models/k/model.json",
                        "char_003_kalts@boc#6^sp_dyn": "models/alt/model.json"}

    def test_static_and_dynamic_are_one_card(self):
        entries = module.normalized_entries(self.skin, self.characters, self.skins,
                                             self.thumbs, self.dynamic)
        self.assertEqual(len(entries), 2)
        dynamic = [row for row in entries if row["renderer"] == "spine"][0]
        self.assertEqual(dynamic["title"], "凯尔希 · 焰")
        self.assertEqual(dynamic["metadata"]["type"], "时装")
        self.assertIn("6星", dynamic["tags"])
        self.assertEqual(dynamic["metadata"]["art_installed"], False)
        self.assertEqual(dynamic["metadata"]["model_installed"], False)
        self.assertIn("%23", dynamic["metadata"]["static_source"])
        self.assertEqual(len({row["id"] for row in entries}), len(entries))

    def test_asset_id_safe(self):
        token = module.asset_key("char_003_kalts@boc#6")
        self.assertRegex(token, r"^ak_[0-9a-f]{20}$")
        self.assertEqual(token, module.asset_key("char_003_kalts@boc#6"))

    def test_model_paths_not_traversable(self):
        model = {"skeleton": {"file": "skeleton.skel"},
                 "atlas": {"file": "skeleton.atlas"},
                 "textures": [{"file": "page0.webp"}]}
        self.assertEqual(module.required_model_files(model),
                         ["skeleton.skel", "skeleton.atlas", "page0.webp"])
        model["atlas"]["file"] = "../etc/passwd"
        with self.assertRaises(ValueError):
            module.required_model_files(model)

    def test_index_is_not_installed(self):
        records = module.normalized_entries(self.skin, self.characters, self.skins,
                                             self.thumbs, self.dynamic)
        self.assertTrue(any(row["preview"] is None for row in records))
        self.assertTrue(all(row["required_files"] for row in records))

    def test_manifest_schema(self):
        with tempfile.TemporaryDirectory() as dirname:
            original = module.MANIFEST
            try:
                module.MANIFEST = Path(dirname) / "manifest.json"
                module.write_manifest(module.normalized_entries(
                    self.skin, self.characters, self.skins, self.thumbs, self.dynamic))
                payload = json.loads(module.MANIFEST.read_text(encoding="utf8"))
                self.assertEqual(payload["schema_version"], 1)
                self.assertEqual(len(payload["assets"]), 2)
            finally:
                module.MANIFEST = original


if __name__ == "__main__":
    unittest.main()
