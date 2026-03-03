import json
import os
import tempfile
import unittest

from engine.game_state import (
    load_game_state_safe,
    save_game_state,
    new_game,
    GameStateLoadError,
)


class GameStateSafeTests(unittest.TestCase):
    def _sample_state(self):
        return {
            "player": {"name": "测试者"},
            "inventory": {"equipped": {}, "backpack": [], "gold": 0},
            "world": {"current_location": "测试区", "current_chapter": "chapter_1"},
            "relationships": {},
            "progress": {"turn_count": 0, "story_flags": [], "active_quests": [], "checkpoints": {}},
        }

    def _minimal_story(self):
        return {
            "story": {"chapters": ["chapter_1"]},
            "default_player": {"name": "测试者"},
            "default_inventory": {"equipped": {}, "backpack": [], "gold": 0},
            "default_world": {"current_location": "测试区"},
            "default_relationships": {},
            "default_progress": {"turn_count": 0},
        }

    def test_safe_load_main_success(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            path = os.path.join(tmpdir, "save.json")
            state = self._sample_state()
            with open(path, "w", encoding="utf-8") as f:
                json.dump(state, f, ensure_ascii=False)

            loaded = load_game_state_safe(path)
            self.assertEqual(loaded["player"]["name"], "测试者")

    def test_safe_load_fallback_to_backup(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            path = os.path.join(tmpdir, "save.json")
            bak = path + ".bak"
            with open(path, "w", encoding="utf-8") as f:
                f.write("{invalid json")
            with open(bak, "w", encoding="utf-8") as f:
                json.dump(self._sample_state(), f, ensure_ascii=False)

            loaded = load_game_state_safe(path, fallback_path=bak)
            self.assertEqual(loaded["world"]["current_location"], "测试区")

    def test_safe_load_callback_on_both_fail(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            path = os.path.join(tmpdir, "save.json")
            bak = path + ".bak"
            with open(path, "w", encoding="utf-8") as f:
                f.write("{invalid")
            with open(bak, "w", encoding="utf-8") as f:
                f.write("{invalid too")

            called = {"hit": False}

            def on_error(_, __):
                called["hit"] = True
                return None

            loaded = load_game_state_safe(path, fallback_path=bak, on_error=on_error)
            self.assertTrue(called["hit"])
            self.assertIsNone(loaded)

    def test_safe_load_raises_without_callback(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            path = os.path.join(tmpdir, "save.json")
            bak = path + ".bak"
            with open(path, "w", encoding="utf-8") as f:
                f.write("{invalid")
            with open(bak, "w", encoding="utf-8") as f:
                f.write("{invalid too")

            with self.assertRaises(GameStateLoadError):
                load_game_state_safe(path, fallback_path=bak)

    def test_save_creates_backup(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            path = os.path.join(tmpdir, "save.json")
            state = self._sample_state()
            save_game_state(state, path)

            backup = path + ".bak"
            self.assertTrue(os.path.exists(path))
            self.assertTrue(os.path.exists(backup))

            with open(path, "r", encoding="utf-8") as f:
                saved = json.load(f)
            with open(backup, "r", encoding="utf-8") as f:
                backed = json.load(f)

            self.assertEqual(saved, backed)

    def test_new_game_structure(self):
        state = new_game(self._minimal_story())
        for key in ("player", "inventory", "world", "relationships", "progress"):
            self.assertIn(key, state)
        self.assertEqual(state["progress"]["turn_count"], 0)


if __name__ == "__main__":
    unittest.main()
