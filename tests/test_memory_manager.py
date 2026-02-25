import os
import tempfile
import unittest

from engine.memory_manager import MemoryManager


class MemoryManagerTests(unittest.TestCase):
    def test_add_trim_and_compress(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            memory_file = os.path.join(tmpdir, "session_memory.json")
            mgr = MemoryManager(
                memory_file=memory_file,
                max_short_term_turns=2,
                summary_trigger_turns=3,
                summary_min_turns=2,
            )

            mgr.add_turn("action1", "result1")
            mgr.add_turn("action2", "result2")
            mgr.add_turn("action3", "result3")

            self.assertEqual(len(mgr.get_short_term()), 2)
            self.assertTrue(mgr.should_compress(turn_count=3))

            summary = mgr.compress_recent(use_llm=False)
            self.assertTrue(summary)
            self.assertEqual(mgr.data["last_summarized_index"], 3)
            self.assertEqual(len(mgr.data["summary"]), 1)

    def test_save_and_load_roundtrip(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            memory_file = os.path.join(tmpdir, "session_memory.json")
            mgr = MemoryManager(memory_file=memory_file)
            mgr.add_turn("hello", "world")
            mgr.save()

            loaded = MemoryManager(memory_file=memory_file)
            loaded.load()
            self.assertEqual(len(loaded.get_short_term()), 1)
            self.assertEqual(loaded.get_short_term()[0]["player_input"], "hello")


if __name__ == "__main__":
    unittest.main()
