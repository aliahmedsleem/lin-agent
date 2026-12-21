from contextlib import closing
from email.message import Message
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import MagicMock, patch

from knowledge import SOURCES, approve, context_for, fetch_excerpt, preview
from lin import connect, system_message


class KnowledgeTests(unittest.TestCase):
    @patch("knowledge.build_opener")
    def test_reads_only_public_catalog_get_and_extracts_text(self, opener):
        response = MagicMock()
        response.headers = Message()
        response.headers["Content-Type"] = "text/html; charset=utf-8"
        response.read.return_value = b"<script>UNTRUSTED_JS</script><p>Public documentation excerpt.</p>"
        opener.return_value.open.return_value.__enter__.return_value = response
        self.assertEqual(fetch_excerpt("python-venv"), "Public documentation excerpt.")
        request = opener.return_value.open.call_args.args[0]
        self.assertEqual(request.get_method(), "GET")
        self.assertEqual(request.full_url, SOURCES["python-venv"]["url"])
        self.assertIsNone(request.data)
        self.assertIsNone(request.get_header("Authorization"))
        with self.assertRaises(ValueError):
            fetch_excerpt("http://localhost/")

    @patch("knowledge.fetch_excerpt", return_value="Only an untrusted website excerpt.")
    def test_staging_approval_and_selected_chat_context(self, fetched):
        with TemporaryDirectory() as tmp, closing(connect(Path(tmp)/"private/lin.db")) as db:
            key, _ = preview(db,"python-venv")
            self.assertEqual(context_for(db,"شنو venv؟"),[])
            self.assertNotIn("untrusted website",system_message(db,"شنو venv؟")["content"])
            with self.assertRaises(ValueError):
                approve(db,"python-venv","stale","معلومة لا لازم تحفظ الآن")
            approve(db,"python-venv",key,"venv يعزل تبعيات المشروع عن غيره")
            self.assertIn("يعزل تبعيات",system_message(db,"شنو venv؟")["content"])
            self.assertNotIn("يعزل تبعيات",system_message(db,"رتبلي يومي")["content"])
            fetched.return_value = "A new version of the untrusted page."
            preview(db,"python-venv")
            self.assertIn("يعزل تبعيات",system_message(db,"شنو venv؟")["content"])
