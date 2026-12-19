import os

os.environ["QT_QPA_PLATFORM"] = "offscreen"
import tempfile
import time
import unittest
from pathlib import Path

from app import QApplication, Window
from test_conversion import fixture


class Interface(unittest.TestCase):
    def test_transfer(self):
        app = QApplication.instance() or QApplication([])
        w = Window()
        w.show()

        def wait():
            for _ in range(300):
                time.sleep(0.02)
                app.processEvents()
                if not w.worker:
                    return
            self.fail("timeout")

        with tempfile.TemporaryDirectory() as tmp:
            src = Path(tmp) / "Example"
            fixture(src)
            w.load(src)
            wait()
            self.assertTrue(w.action.isEnabled())
            w.action.click()
            wait()
            self.assertTrue(w.show_folder.isEnabled(), w.status.text())
            self.assertTrue((w.saved / "report.json").exists())
            w.close()
