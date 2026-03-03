import unittest

from engine.turtle_soup_agent import (
    answer_code_from_value,
    answer_code_from_expected,
    answer_code_to_text,
)


class TurtleAnswerCodeTests(unittest.TestCase):
    def test_answer_code_from_value(self):
        self.assertEqual(answer_code_from_value("是"), "YES")
        self.assertEqual(answer_code_from_value("現在不能說"), "BLOCK")
        self.assertEqual(answer_code_from_value("No"), "NO")

    def test_answer_code_from_expected(self):
        self.assertEqual(answer_code_from_expected("是", None), "YES")
        self.assertEqual(answer_code_from_expected(None, "BLOCK"), "BLOCK")

    def test_answer_code_to_text(self):
        self.assertEqual(answer_code_to_text("zh-Hans", "YES"), "是")
        self.assertEqual(answer_code_to_text("zh-Hant", "BLOCK"), "現在不能說")
        self.assertEqual(answer_code_to_text("en-US", "NO"), "No")


if __name__ == "__main__":
    unittest.main()
