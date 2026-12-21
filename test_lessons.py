from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from lin import connect, system_message
from lessons import example_context, procedure, remove_lesson, save_lesson, lessons


class LessonTests(unittest.TestCase):
    def test_saved_correction_retrieved_for_reworded_question_after_reopening(self):
        with TemporaryDirectory() as tmp:
            path = Path(tmp)/"private/lin.db"
            with closing(connect(path)) as db:
                save_lesson(db, {"kind":"correction","title":"أولوية الاستمارة",
                    "trigger":"عندي استمارة تسليم وموعد قريب",
                    "text":"ابدأ بالاستمارة لأن موعدها أقرب، وبعدها رتّب الملفات."})
            with closing(connect(path)) as db:
                question = "شلون أرتب استمارة التسليم إذا الموعد قريب؟"
                self.assertIn("موعدها أقرب",example_context(db,question))
                self.assertIn("موعدها أقرب",system_message(db,question)["content"])
                self.assertNotIn("موعدها أقرب",system_message(db,"شلون أشغل الموسيقى؟")["content"])
                remove_lesson(db,lessons(db)[0]["id"])
                self.assertEqual("",example_context(db,question))

    def test_procedure_is_saved_text_not_run(self):
        with TemporaryDirectory() as tmp, closing(connect(Path(tmp)/"private/lin.db")) as db:
            save_lesson(db, {"kind":"procedure","title":"مراجعة اليوم","trigger":"",
                             "text":"١. اكتب المنجز.\n٢. حدد أول مهمة لباچر."})
            self.assertIn("حدد أول مهمة",procedure(db,"شنو خطوات مراجعة اليوم؟"))
            self.assertIsNone(procedure(db,"نفذي مراجعة اليوم"))
            self.assertIsNone(procedure(db,"شنو خطوات مراجعة الغد؟"))
