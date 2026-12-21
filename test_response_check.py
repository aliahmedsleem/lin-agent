import unittest
from response_check import CASES, measure


class ResponseCheckTests(unittest.TestCase):
    def test_uses_clean_memory_and_measures_first_visible_text(self):
        sent = []
        def fake(model, messages):
            sent.append((model, messages))
            yield " "
            yield "هلا"
            yield " بيك"
        ticks = iter([5, 5.5, 6.125])
        result = measure("fake", CASES["clarify"][0], fake, lambda: next(ticks))
        self.assertEqual(result["first_text_seconds"], 0.5)
        self.assertEqual(result["total_seconds"], 1.125)
        self.assertEqual(result["answer"].strip(), "هلا بيك")
        self.assertEqual(sent[0][0], "fake")
        self.assertTrue(sent[0][1][0]["content"].endswith("[]"))
        self.assertIn("الموعد الأقرب",sent[0][1][0]["content"])
        self.assertEqual(sent[0][1][-1]["content"], CASES["clarify"][0])

    def test_empty_model_response_is_not_successful(self):
        ticks = iter([1, 2])
        with self.assertRaises(ValueError):
            measure("fake", "test", lambda *_: iter(["", " "]), lambda: next(ticks))
