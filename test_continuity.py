from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from continuity import checkpoints, profile, recall, save_point, save_profile
from lin import connect, system_message


class ContinuityTests(unittest.TestCase):
    def test_profile_and_checkpoint_survive_reopening(self):
        with TemporaryDirectory() as tmp:
            path = Path(tmp)/"private/lin.db"
            with closing(connect(path)) as db:
                save_profile(db,{"address":"اسم تجريبي","tone":"direct","preferences":"اعرض النتيجة أولاً"})
                save_point(db,{"title":"Demo","decision":"اختبرنا الذاكرة","next_step":"نختبر جلسة جديدة"})
            with closing(connect(path)) as db:
                self.assertEqual(profile(db)["address"],"اسم تجريبي")
                self.assertIn("نختبر جلسة جديدة",recall(db,"وين وقفنا؟"))
                self.assertIn("اسم تجريبي",system_message(db,"هلا")["content"])
                self.assertNotIn("اختبرنا الذاكرة",system_message(db,"هلا")["content"])
                self.assertIn("اختبرنا الذاكرة",system_message(db,"تحديث Demo اليوم")["content"])

    def test_multiple_projects_prompt_for_choice_and_update_in_place(self):
        with TemporaryDirectory() as tmp, closing(connect(Path(tmp)/"private/lin.db")) as db:
            save_point(db,{"title":"Alpha","decision":"أول قرار","next_step":"خطوة"})
            save_point(db,{"title":"Beta","decision":"ثاني قرار","next_step":"خطوة ثانية"})
            self.assertIn("تقصد أي مشروع",recall(db,"وين وصلنا؟"))
            self.assertIn("ثاني قرار",recall(db,"وين وقفنا بمشروع Beta؟"))
            self.assertIsNone(recall(db,"شنو اسمي؟"))
            save_point(db,{"title":"alpha","decision":"قرار أحدث","next_step":"خطوة جديدة"})
            self.assertEqual(len(checkpoints(db)),2)
            self.assertIn("قرار أحدث",recall(db,"وين وقفنا Alpha؟"))
