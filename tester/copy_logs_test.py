"""Kör med python -m unittest tester.copy_logs_test."""
import tempfile
import unittest
from pathlib import Path

from core.log_archive import clipboard_log_text


class CopyLogsTest(unittest.TestCase):
    def test_full_active_text_without_archive(self):
        with tempfile.TemporaryDirectory() as tmp:
            logs = Path(tmp)
            self.assertEqual(clipboard_log_text(logs), '')
            text = 'Åtgärd\n' * 10000
            (logs / 'todo_app.log').write_text(text, encoding='utf-8')
            (logs / 'fel.log').write_bytes(b'aktivt fel\xff')
            (logs / 'arkiv').mkdir()
            (logs / 'arkiv' / 'gammal.log').write_text('historik')
            self.assertEqual(clipboard_log_text(logs),
                             '===== fel.log =====\naktivt fel\ufffd\n\n===== todo_app.log =====\n' + text)
