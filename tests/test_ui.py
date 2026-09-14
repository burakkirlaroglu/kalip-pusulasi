"""Real Qt widgets, no real Mac capture. QT_QPA_PLATFORM=offscreen is useful in CI."""
import tempfile
import unittest
from pathlib import Path

from PySide6.QtCore import QBuffer, QIODevice
from PySide6.QtGui import QColor, QImage
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from kalip_pusulasi.app import MainWindow, STYLE
from kalip_pusulasi.storage import Store


class FakeMacEngine:
    def windows(self):
        return [{'id': 42, 'label': 'TV — Test', 'apple_tv': True}]

    def capture_and_read(self, *_):
        image = QImage(500, 120, QImage.Format.Format_RGB32)
        image.fill(QColor('#202020'))
        buffer = QBuffer()
        buffer.open(QIODevice.OpenModeFlag.WriteOnly)
        image.save(buffer, 'PNG')
        return 'Despite the rain, we went out.', bytes(buffer.data())


class UITests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])
        cls.app.setStyle('Fusion')
        cls.app.setStyleSheet(STYLE)
        cls.app.setQuitOnLastWindowClosed(False)

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.window = MainWindow(Store(Path(self.temp.name) / 'words.sqlite3'))
        self.window.show()
        QTest.qWait(60)

    def tearDown(self):
        self.window.close()
        for _ in range(100):
            if self.window.closed_store:
                break
            QTest.qWait(20)
        self.assertTrue(self.window.closed_store, 'worker thread shuts down cleanly')
        self.temp.cleanup()

    def test_recall_buttons_and_storage(self):
        w = self.window
        w.tabs.setCurrentIndex(1)
        w.next_card()
        self.assertIsNotNone(w.current)
        self.assertFalse(w.revealed)
        w.card.reveal_button.click()
        self.assertTrue(w.revealed)
        current_id = w.current.id
        w.card.known_button.click()
        self.assertTrue(next(x for x in w.words if x.id == current_id).known)
        self.assertNotEqual(w.current.id, current_id)
        w.toggle_auto()
        self.assertTrue(w.auto.isActive())
        w.tabs.setCurrentIndex(2)
        self.assertFalse(w.auto.isActive())
        w.bulk.setPlainText('check in | kayıt yaptırmak | Yeni örnek. | We check in today. | Bugün kayıt yaptırıyoruz.')
        w.add_words()
        self.assertEqual(len(w.words), 41)
        w.search.setText('check in')
        self.assertEqual(w.table.rowCount(), 1)
        w.table.selectRow(0)
        self.assertEqual(w.current.term, 'check in')
        w.edit_selected()
        self.assertIn('We check in today.', w.bulk.toPlainText())
        w.show_floating()
        self.assertTrue(w.floating.isVisible())
        self.assertEqual(w.floating.card.term.text(), 'check in')

    def test_srt_seek_pause(self):
        w = self.window
        w.tabs.setCurrentIndex(3)
        w.open_subtitle_path(Path(__file__).resolve().parents[1] / 'demo.srt')
        w.toggle_srt()
        w.tick()
        self.assertEqual(w.current.term, 'despite')
        w.toggle_srt()
        frozen = w.position()
        QTest.qWait(150)
        self.assertEqual(w.position(), frozen)
        w.seek(7)
        w.toggle_srt()
        w.tick()
        self.assertEqual(w.current.term, 'as well')

    def test_worker_and_stale_result(self):
        w = self.window
        w.worker.engine = FakeMacEngine()
        w.windows.addItem('TV — Test', 42)
        w.start_capture()
        for _ in range(50):
            QTest.qWait(30)
            if w.current:
                break
        self.assertEqual(w.current.term, 'despite')
        token = w.token
        w.stop_capture()
        self.assertEqual(w.source, 'idle')
        self.assertIsNone(w.preview.pixmap()) if w.preview.pixmap() is None else self.assertTrue(w.preview.pixmap().isNull())
        w.work_completed(token, 'capture', ('I will give up.', b''), '')
        self.assertEqual(w.current.term, 'despite')


if __name__ == '__main__':
    unittest.main()
