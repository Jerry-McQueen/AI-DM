import os
import unittest

from engine.i18n import (
    normalize_lang,
    load_app_locale,
    t,
    set_current_language,
    get_current_language,
)


class I18NTests(unittest.TestCase):
    def setUp(self):
        self.project_dir = os.path.join(os.path.dirname(__file__), "..")

    def test_normalize_lang_alias(self):
        self.assertEqual(normalize_lang("zh-cn"), "zh-Hans")
        self.assertEqual(normalize_lang("zh-tw"), "zh-Hant")
        self.assertEqual(normalize_lang("en"), "en-US")
        self.assertEqual(normalize_lang("unknown"), "zh-Hans")

    def test_load_and_fallback_hit(self):
        load_app_locale(self.project_dir, "en-US", fallback="zh-Hans")
        # test.only_zh_hans 仅存在于简体语言包，应从 fallback 命中
        self.assertEqual(t("test.only_zh_hans", "en-US"), "仅简体存在")

    def test_set_get_current_language(self):
        set_current_language("zh-Hant")
        self.assertEqual(get_current_language(), "zh-Hant")


if __name__ == "__main__":
    unittest.main()
