from contextlib import closing
from http.client import HTTPConnection
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Thread
import unittest
from unittest.mock import patch
from urllib.request import urlopen

from lin import connect
from web import Workspace


class WorkspaceTests(unittest.TestCase):
    def setUp(self):
        self.tmp = TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        path = Path(self.tmp.name) / "private/lin.db"
        with closing(connect(path)):
            pass
        self.server = Workspace(0,path,"demo",True,"test-not-a-secret")
        self.thread = Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)

    def post(self, endpoint, body, origin=None, key="test-not-a-secret", host=None):
        with closing(HTTPConnection("127.0.0.1",self.server.server_port,timeout=3)) as conn:
            conn.request("POST","/api/" + endpoint, json.dumps(body),
                         {"Host":host or self.server.host,"Origin":origin or self.server.origin,
                          "Content-Type":"application/json","Authorization":"Bearer " + key})
            result = conn.getresponse()
            return result.status, result.read()

    def test_local_assets_and_private_routes(self):
        with urlopen(self.server.origin, timeout=3) as r:
            self.assertIn("frame-ancestors 'none'",r.headers["Content-Security-Policy"])
            self.assertIn('dir="rtl"',r.read().decode())
        self.assertEqual(self.post("state",{},key="wrong")[0],401)
        self.assertEqual(self.post("state",{},origin="http://example.invalid")[0],403)
        self.assertEqual(self.post("state",{},host="example.invalid")[0],403)

    def test_memory_and_skill_permissions(self):
        self.assertEqual(self.post("action",{"action":"unsupported","value":""})[0],400)
        self.assertEqual(self.post("action",{"action":"remember","value":"demo note"})[0],200)
        _, raw = self.post("state",{})
        self.assertEqual(json.loads(raw)["notes"], [[1,"demo note"]])
        self.post("action",{"action":"teach","value":"count notes_count"})
        _, raw = self.post("action",{"action":"run","value":"count"})
        self.assertIn("1",json.loads(raw)["message"])
        self.post("action",{"action":"forget","value":"1"})
        self.assertEqual(json.loads(self.post("state",{})[1])["notes"],[])

    def test_stream_terminal_event(self):
        status, raw = self.post("chat",{"text":"Hello","history":[]})
        self.assertEqual(status,200)
        events = [json.loads(line) for line in raw.splitlines()]
        self.assertIn("delta",events[0])
        self.assertEqual(events[-1],{"done":True})
        self.assertEqual(self.post("chat",{"text":"hello","history":[{"role":"system","content":"no"}]})[0],400)


    @patch("web.stream_chat", return_value=iter(["هلا بيك"]))
    def test_chat_applies_persona_and_forwards_latest_correction(self, stream):
        self.server.demo = False
        self.post("action", {"action":"remember","value":"اسمي تجربة"})
        code, raw = self.post("chat", {"text":"هذا مو اسمي","history":[]})
        self.assertEqual(code, 200)
        self.assertIn("هلا بيك", raw.decode())
        model, messages = stream.call_args.args
        self.assertEqual(model, "demo")
        self.assertIn("لا تخمّن اسماً", messages[0]["content"])
        self.assertIn("اسمي تجربة", messages[0]["content"])
        self.assertEqual(messages[-1]["content"], "هذا مو اسمي")

    def test_continuity_is_private_and_recall_does_not_need_model(self):
        self.assertEqual(self.post("continuity",{"action":"profile","address":"اختبار","tone":"warm"},key="wrong")[0],401)
        self.assertEqual(self.post("continuity",{"action":"profile","address":"اختبار","tone":[]})[0],400)
        self.assertEqual(self.post("continuity",{"action":"profile","address":"اختبار","tone":"warm"})[0],200)
        self.assertEqual(self.post("continuity",{"action":"checkpoint","title":"Demo","decision":"تجربة ناجحة",
                                                 "next_step":"جرّب جلسة جديدة"})[0],200)
        with patch("web.stream_chat") as model:
            self.server.demo = False
            status, raw = self.post("chat",{"text":"وين وقفنا؟","history":[]})
            self.assertEqual(status,200)
            self.assertIn("جرّب جلسة جديدة",raw.decode())
            model.assert_not_called()
        _, raw = self.post("state",{})
        payload = json.loads(raw)
        self.assertEqual(payload["profile"]["address"],"اختبار")
        self.post("continuity",{"action":"remove","id":payload["points"][0]["id"]})
        self.assertEqual(json.loads(self.post("state",{})[1])["points"],[])

    def test_baghdad_clock_and_update_status_do_not_use_the_model(self):
        self.server.demo = False
        with patch("web.stream_chat") as model:
            for prompt, expected in [("كم الوقت حاليا في بغداد","حسب ساعة السيرفر"),
                                     ("بيش الساعه هسه","حسب ساعة السيرفر"),
                                     ("اي اريد اعرف بيش الساعه هسه","حسب ساعة السيرفر"),
                                     ("اريد اعرف الوقت حاليا في بغداد","حسب ساعة السيرفر"),
                                     ("تكدرين تحدثين نفسك؟","ما أعدّل كودي")]:
                status, raw = self.post("chat",{"text":prompt,"history":[]})
                self.assertEqual(status, 200)
                self.assertIn(expected, raw.decode())
            model.assert_not_called()

    def test_learned_correction_marked_only_on_relevant_response(self):
        payload = {"action":"save","kind":"correction","title":"أولوية الاستمارة","trigger":"استمارة تسليم موعد قريب",
                   "text":"ابدأ بالاستمارة لأن موعدها أقرب"}
        self.assertEqual(self.post("lesson",payload,key="wrong")[0],401)
        self.assertEqual(self.post("lesson",payload)[0],200)
        self.server.demo = False
        with patch("web.stream_chat",side_effect=lambda *_:iter(["رد تجريبي"])) as mock:
            _, raw = self.post("chat",{"text":"استمارة التسليم الموعد قريب","history":[]})
            self.assertIn("أولوية الاستمارة",raw.decode())
            self.assertIn("ابدأ بالاستمارة",mock.call_args.args[1][0]["content"])
            _, raw = self.post("chat",{"text":"ساعدني أختار فيلم","history":[]})
            self.assertNotIn("lesson",raw.decode())
            self.assertNotIn("ابدأ بالاستمارة",mock.call_args.args[1][0]["content"])

if __name__ == "__main__":
    unittest.main()
