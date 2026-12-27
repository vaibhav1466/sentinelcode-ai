import os
import tempfile
import time
import unittest
from importlib.util import find_spec
from pathlib import Path
from unittest.mock import patch

from sentinelcode.gui.demo import populate
from sentinelcode.workspace import Workspace

HAS_QT = find_spec("PySide6") is not None
if HAS_QT:
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtTest import QTest
    from PySide6.QtWidgets import QApplication, QMessageBox
    from sentinelcode.gui.window import AddRequirements, NewProject, Window


@unittest.skipUnless(HAS_QT, "Install the gui extra to test the desktop")
class DesktopTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])
        cls.app.setStyle("Fusion")

    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.base = Path(temp.name)

    def wait(self):
        deadline = time.monotonic() + 10
        while self.win.task is not None and time.monotonic() < deadline:
            QTest.qWait(10)
        self.app.processEvents()
        self.assertIsNone(self.win.task)

    def launch(self, demo=True):
        store = populate(self.base) if demo else Workspace(self.base / "private")
        self.win = Window(store, demo=demo)
        self.win.show()
        self.addCleanup(self.win.close)
        self.wait()
        return self.win

    def test_desktop_workflow(self):
        window = self.launch()
        self.assertEqual(window.overview.gate.text(), "Needs review")
        window.tabs[2].click()
        self.wait()
        self.assertEqual(window.files.grid.rowCount(), 9)
        window.files.mode.setCurrentText("Deleted")
        window.files.load()
        self.wait()
        self.assertEqual(window.files.grid.rowCount(), 1)
        window.open_code("Audit-retention")
        q = window.queue
        self.assertFalse(q.save.isEnabled())
        q.choices["accepted"].click()
        self.assertTrue(q.save.isEnabled())
        q.save.click()
        self.wait()
        self.assertEqual(window.view.counts["accepted"], 5)
        self.assertEqual(window.history.grid.rowCount(), 6)
        self.assertFalse(q.save.isEnabled())
        q.next.click()
        self.assertEqual(q.code.text(), "Release-approval")
        window.switch_snapshot(1)
        self.wait()
        self.assertTrue(window.readonly.isVisible())
        self.assertFalse(q.save.isVisible())
        self.assertFalse(q.add.isVisible())
        self.assertFalse(window.capture.isVisible())
        self.assertFalse(q.choices["rejected"].isEnabled())
        window.reload()
        self.wait()
        self.assertEqual(window.view.counts["accepted"], 5)
        with patch.object(window, "exported") as inform:
            window.export.click()
            self.wait()
            directory = inform.call_args.args[0]
            self.assertTrue((directory / "review.html").exists())

    def test_project_setup(self):
        window = self.launch(False)
        self.assertTrue(window.start.isVisible())
        tree = self.base / "repo"
        tree.mkdir()
        dialog = NewProject(window)
        dialog.name.setText("sample")
        dialog.path.setText(str(tree))
        self.assertFalse(dialog.create.isEnabled())
        dialog.confirm.setChecked(True)
        self.assertTrue(dialog.create.isEnabled())
        with patch("sentinelcode.gui.window.NewProject", return_value=dialog), patch.object(
                dialog, "exec", return_value=True):
            window.new_project()
            self.wait()
        self.assertEqual(window.view.gate, "No requirements")
        batch = AddRequirements(window)
        batch.editor.setPlainText("A\nA")
        self.assertFalse(batch.save.isEnabled())
        batch.editor.setPlainText("A\nB")
        self.assertTrue(batch.save.isEnabled())
        with patch("sentinelcode.gui.window.AddRequirements", return_value=batch), patch.object(
                batch, "exec", return_value=True):
            window.add_requirements()
            self.wait()
        self.assertEqual(window.view.requirements, {"A": "pending", "B": "pending"})
        with patch.object(QMessageBox, "question", return_value=QMessageBox.Yes):
            window.capture.click()
            self.wait()
        self.assertEqual(len(window.view.snapshots), 2)

    def test_stale_snapshot_refresh(self):
        window = self.launch()
        window.open_code("Release-approval")
        window.store.snapshot(window.view.name)
        with patch.object(QMessageBox, "warning") as warn:
            window.queue.choices["accepted"].click()
            window.queue.save.click()
            self.wait()
            warn.assert_called_once()
        window.refresh.click()
        self.wait()
        self.assertEqual(window.view.counts["pending"], 8)
