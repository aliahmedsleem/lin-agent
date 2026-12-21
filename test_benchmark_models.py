from io import BytesIO
import json
import unittest
from unittest.mock import MagicMock, patch
from pathlib import Path
from tempfile import TemporaryDirectory
from contextlib import redirect_stdout
from io import StringIO
import os
from benchmark_models import BASE, CASES, MODELS, run_pair, sample, main


class BenchmarkTests(unittest.TestCase):
    def test_stream_counts_text_not_thinking_and_never_sends_private_context(self):
        client = MagicMock()
        response = BytesIO(b'{"message":{"thinking":"ignore"},"done":false}\n'
                           b'{"message":{"content":"answer"},"done":false}\n'
                           b'{"done":true,"done_reason":"stop"}\n')
        client.open.return_value.__enter__.return_value = response
        ticks = iter([10,12.7,14])
        result = sample(client,MODELS[1],["synthetic"],4096,0,lambda:next(ticks))
        self.assertEqual(result["first_text_seconds"],2.7)
        self.assertEqual(result["total_seconds"],4)
        self.assertEqual(result["answer"],"answer")
        req = client.open.call_args.args[0]
        self.assertEqual(req.full_url,BASE+"/api/chat")
        data = json.loads(req.data)
        self.assertFalse(data["think"])
        self.assertEqual(data["keep_alive"],0)
        self.assertEqual(data["options"]["num_ctx"],4096)
        self.assertEqual(data["messages"][-1]["content"],"synthetic")
        self.assertEqual(len(data["messages"]),2)

    def test_pair_has_identical_cases_and_blind_mapping(self):
        calls = []
        def generate(client,model,turns,context,keep_alive):
            calls.append((model,turns,context,keep_alive))
            return {"answer":"synthetic answer","first_text_seconds":1.5,"total_seconds":2,"truncated":False}
        report, key = run_pair(None,*MODELS,generate=generate,shuffle=lambda x:x.reverse())
        self.assertEqual(key,{"A":MODELS[1],"B":MODELS[0]})
        self.assertNotIn(MODELS[0],json.dumps(report))
        self.assertEqual(len(report["cases"]),8)
        self.assertEqual([x[1] for x in calls[:9]],[x[1] for x in calls[9:]])
        self.assertEqual([i for i,x in enumerate(calls) if x[-1]==0],[8,17])
        self.assertEqual(report["models"]["A"]["completed_cases"],len(CASES))

    def test_incomplete_case_remains_explicit(self):
        def fail(*_):
            raise ValueError("incomplete")
        report,_ = run_pair(None,*MODELS,generate=fail)
        self.assertEqual(report["models"]["B"]["completed_cases"],0)
        self.assertIn("error",report["cases"][0]["responses"]["A"])

    @patch("benchmark_models.metadata")
    @patch("benchmark_models.run_pair")
    def test_entrypoint_creates_separate_reports(self, run, meta):
        meta.side_effect = [{"models":[{"name":m,"digest":"dummy-digest"} for m in MODELS]},{"version":"demo"}]
        run.return_value = ({"models":{"A":{"completed_cases":8},"B":{"completed_cases":8}}},{"A":MODELS[0],"B":MODELS[1]})
        with TemporaryDirectory() as tmp:
            root = Path.cwd()
            try:
                os.chdir(tmp)
                with redirect_stdout(StringIO()):
                    self.assertEqual(main([]),0)
                blind, = Path("local").glob("comparison-*/blind-report.json")
                self.assertNotIn(MODELS[0],blind.read_text())
                self.assertIn(MODELS[0],(blind.parent/"model-key.json").read_text())
            finally:
                os.chdir(root)
