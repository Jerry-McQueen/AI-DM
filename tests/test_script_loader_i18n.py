import os
import tempfile
import unittest

from engine.script_loader import load_story, load_chapter


class ScriptLoaderI18NTests(unittest.TestCase):
    def _write(self, path: str, text: str):
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            f.write(text)

    def test_overlay_deep_merge_and_list_replace(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            self._write(
                os.path.join(tmpdir, "manifest.yaml"),
                """
module:
  files:
    story: "story.yaml"
    npcs: "npcs.yaml"
    chapters_dir: "chapters"
""",
            )
            self._write(
                os.path.join(tmpdir, "story.yaml"),
                """
a:
  nested:
    k: 1
  list: [1, 2]
""",
            )
            self._write(
                os.path.join(tmpdir, "npcs.yaml"),
                "npcs: {}\n",
            )
            self._write(
                os.path.join(tmpdir, "chapters", "chapter_1.yaml"),
                "chapter:\n  id: chapter_1\n",
            )
            self._write(
                os.path.join(tmpdir, "locales", "en-US", "story.yaml"),
                """
a:
  nested:
    k: 9
    new: 2
  list: [9]
""",
            )

            data = load_story(module_dir=tmpdir, lang="en-US")
            self.assertEqual(data["a"]["nested"]["k"], 9)
            self.assertEqual(data["a"]["nested"]["new"], 2)
            self.assertEqual(data["a"]["list"], [9])

    def test_chapter_fallback_when_overlay_missing(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            self._write(
                os.path.join(tmpdir, "manifest.yaml"),
                """
module:
  files:
    story: "story.yaml"
    npcs: "npcs.yaml"
    chapters_dir: "chapters"
""",
            )
            self._write(os.path.join(tmpdir, "story.yaml"), "story: {}\n")
            self._write(os.path.join(tmpdir, "npcs.yaml"), "npcs: {}\n")
            self._write(
                os.path.join(tmpdir, "chapters", "chapter_1.yaml"),
                "chapter:\n  id: chapter_1\n  name: 基础章节\n",
            )

            chapter = load_chapter("chapter_1", module_dir=tmpdir, lang="en-US")
            self.assertEqual(chapter["chapter"]["name"], "基础章节")


if __name__ == "__main__":
    unittest.main()
