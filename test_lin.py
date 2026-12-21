import io
import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock, patch
from contextlib import closing
from lin import command, connect, stream_chat, system_message, MODEL_URL


class LinTests(unittest.TestCase):
    def test_memory_is_explicit_and_persists(self):
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "private/lin.db"
            with closing(connect(path)) as db:
                self.assertIn("انحفظت", command(db, "/remember تجربة", path.parent))
            with closing(connect(path)) as db:
                self.assertIn("تجربة", command(db, "/memory", path.parent))
                self.assertIn("انمسحت", command(db, "/forget 1", path.parent))
                self.assertNotIn("تجربة", command(db, "/memory", path.parent))
            if os.name == "posix":
                self.assertEqual(path.stat().st_mode & 0o777, 0o600)

    def test_skills_allowlist(self):
        with TemporaryDirectory() as tmp, closing(connect(Path(tmp)/"data/lin.db")) as db:
            directory = Path(tmp)
            self.assertIn("فقط", command(db, "/teach unknown unsupported", directory))
            self.assertIn("انحفظت", command(db, "/teach notes notes_count", directory))
            self.assertIn("0", command(db, "/run notes", directory))
            self.assertIn("مسموحة", command(db, "/run unknown", directory))

    @patch("lin.build_opener")
    def test_streaming_checked_at_fixed_local_address(self, make):
        opener = make.return_value
        context = Mock()
        context.__enter__ = Mock(return_value=io.BytesIO(
            b'{"message":{"content":"hello "},"done":false}\n{"message":{"content":"there"},"done":true}\n'))
        context.__exit__ = Mock(return_value=False)
        opener.open.return_value = context
        self.assertEqual("".join(stream_chat("model", [{"role":"user","content":"hi"}])), "hello there")
        request = opener.open.call_args.args[0]
        self.assertEqual(request.full_url, MODEL_URL)
        self.assertTrue(json.loads(request.data)["stream"])
        self.assertEqual(json.loads(request.data)["options"]["temperature"], 0.25)

    def test_persona_uses_only_explicit_identity_context(self):
        with TemporaryDirectory() as tmp, closing(connect(Path(tmp)/"private/lin.db")) as db:
            first = system_message(db)
            self.assertEqual(first["role"], "system")
            self.assertIn("لا تخمّن اسماً", first["content"])
            self.assertIn("اعتذري", first["content"])
            self.assertIn("احچي وياي بالعراقي", first["content"])
            self.assertTrue(first["content"].endswith("[]"))
            command(db, "/remember اسمي تجربة", Path(tmp))
            self.assertTrue(system_message(db)["content"].endswith('["اسمي تجربة"]'))

    def test_demo_cli(self):
        with TemporaryDirectory() as tmp:
            p = subprocess.run([sys.executable,"lin.py","--demo","--db",str(Path(tmp)/"state"/"lin.db")],
                input="سلام\n/remember مثال\n/memory\n/quit\n", capture_output=True, text=True)
            self.assertEqual(p.returncode, 0, p.stderr)
            self.assertIn("بلا نموذج", p.stdout)
            self.assertIn("1: مثال", p.stdout)
