"""Kör med python -m unittest tester.update_safety_test."""
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from core import update_watchdog, updater


class UpdateSafetyTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.app = Path(temp.name).resolve()
        self.main = self.app / "main.pyw"
        self.main.write_bytes(b"old")
        self.info = updater.UpdateInfo(files={"main.pyw": b"new"}, changed=["main.pyw"])

    def test_no_watchdog_no_change(self):
        with patch.object(update_watchdog, "copy_self_to", return_value=False):
            with self.assertRaises(updater.UpdateError):
                updater.apply_update(self.app, self.info)
        self.assertEqual(self.main.read_bytes(), b"old")

    def test_manifest_failure_rolls_back(self):
        with patch.object(update_watchdog, "write_manifest", side_effect=OSError("disk full")):
            with self.assertRaises(updater.UpdateError):
                updater.apply_update(self.app, self.info)
        self.assertEqual(self.main.read_bytes(), b"old")

    def test_protected_destination_rejected_before_writing(self):
        self.info.changed.append("DATA/active.json")
        with self.assertRaises(updater.UpdateError):
            updater.apply_update(self.app, self.info)
        self.assertEqual(self.main.read_bytes(), b"old")

    def test_windows_alias_to_protected_path_is_rejected(self):
        for name in ('data./active.json', 'js /settings.json'):
            with self.subTest(name=name), self.assertRaises(updater.UpdateError):
                updater.apply_update(self.app, updater.UpdateInfo(
                    files={name: b'unexpected'}, changed=[name]))
        self.assertEqual(self.main.read_bytes(), b'old')

    def test_successful_update_preserves_local_tasks_and_settings(self):
        paths = [self.app / 'data' / 'active.json', self.app / 'js' / 'settings.json']
        for path in paths:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(b'local content')
        updater.apply_update(self.app, self.info)
        self.assertEqual(self.main.read_bytes(), b'new')
        for path in paths:
            self.assertEqual(path.read_bytes(), b'local content')
