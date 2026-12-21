from datetime import datetime, timezone
import unittest
from unittest.mock import patch

from local_facts import local_fact


class LocalFactTests(unittest.TestCase):
    def test_fixed_evening_in_baghdad_matches_all_sample_questions(self):
        time = datetime(2026,12,21,19,8,tzinfo=timezone.utc)
        for question in ("زين لين تعرفين الساعه هسه شكد ؟", "كم الوقت حالياً في بغداد",
                         "شگد الساعة ببغداد؟"):
            self.assertIn("10:08 مساءً",local_fact(question,time))
        self.assertIn("12:00 صباحاً",local_fact("كم الساعة", datetime(2026,12,21,21,0,tzinfo=timezone.utc)))

    def test_followups_and_iraqi_baish_use_clock_without_model(self):
        time = datetime(2026,12,21,19,16,tzinfo=timezone.utc)
        for question in ("بيش الساعه هسه", "اي اريد اعرف بيش الساعه هسه",
                         "اريد اعرف الوقت حاليا في بغداد", "أريد أن أعرف الوقت الآن ببغداد",
                         "هسه شكد الساعة؟", "الساعة بيش هسه؟"):
            with self.subTest(question=question):
                self.assertIn("10:16 مساءً",local_fact(question,time))
        self.assertIsNone(local_fact("بيش سعر الساعة؟"))
        self.assertIsNone(local_fact("بيش الساعة للبيع؟"))

    def test_never_confuses_other_city_with_baghdad(self):
        self.assertIn("ما راح أخمّن",local_fact("كم الوقت في لندن"))
        self.assertIsNone(local_fact("متى يداومون باچر؟"))

    def test_missing_timezone_data_does_not_guess(self):
        from zoneinfo import ZoneInfoNotFoundError
        with patch("local_facts.ZoneInfo",side_effect=ZoneInfoNotFoundError):
            self.assertIn("ما گدرت",local_fact("شكد الساعة؟"))

    def test_state_actual_update_capabilities(self):
        response = local_fact("تكدرين تحدثين نفسك ؟")
        self.assertIn("ما أعدّل كودي",response)
        self.assertIn("تراجعها وتعتمدها",response)
