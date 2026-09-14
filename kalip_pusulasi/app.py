from __future__ import annotations

import sys
import time
from pathlib import Path

from PySide6.QtCore import Qt, QThread, QTimer, Signal, Slot
from PySide6.QtGui import QFont, QPixmap
from PySide6.QtWidgets import (
    QApplication, QComboBox, QFileDialog, QFrame, QHBoxLayout, QHeaderView,
    QLabel, QLineEdit, QMainWindow, QMessageBox, QPlainTextEdit, QPushButton,
    QScrollArea, QSlider, QSpinBox, QTabWidget, QTableWidget, QTableWidgetItem,
    QVBoxLayout, QWidget, QAbstractItemView,
)

from .core import MatchQueue, RecallDeck, Word, format_time, normalize, parse_bulk, parse_subtitles, parse_time
from .storage import Store
from .worker import CaptureWorker

STYLE = """
QWidget { background: #111b17; color: #eaf1e6; font-size: 14px; }
QLabel { background: transparent; }
QLabel#title { font-size: 29px; font-weight: 700; }
QLabel#subtitle, QLabel#status { color: #b0c2b0; }
QFrame#panel { background: #1b2921; border: 1px solid #35473a; border-radius: 15px; }
QPushButton { background: #293b2d; border: 1px solid #49604b; border-radius: 8px; padding: 10px 14px; }
QPushButton:hover { border-color: #c7ee9d; }
QPushButton:disabled { color: #70816e; border-color: #344635; }
QPushButton#primary { background: #c5ed9b; color: #1d301a; font-weight: 600; }
QLineEdit, QPlainTextEdit, QComboBox, QSpinBox { background: #17251c; border: 1px solid #49604b; border-radius: 7px; padding: 8px; selection-background-color: #597541; }
QTabWidget::pane { border: 0; }
QTabBar::tab { background: #26382a; padding: 11px 13px; margin-right: 4px; border-radius: 7px; }
QTabBar::tab:selected { background: #c5ed9b; color: #1c301a; }
QTableWidget { background: #19291e; gridline-color: #334936; border: 1px solid #334936; }
QHeaderView::section { background: #293c2c; padding: 8px; border: 0; }
QSlider::groove:horizontal { height: 6px; background: #344f34; }
QSlider::handle:horizontal { background: #c5ed9b; width: 17px; margin: -6px 0; border-radius: 8px; }
QFrame#card { background: #d6ecbe; border-radius: 14px; }
QFrame#card QLabel { color: #20371a; background: transparent; }
QFrame#card QLabel#term { font-size: 28px; font-weight: 700; }
QFrame#card QLabel#meaning { font-size: 19px; font-weight: 600; }
QFrame#card QPushButton { color: #20371a; background: #eef8e6; border-color: #a0bb8c; padding: 8px; }
QScrollArea { border: 0; }
"""


def label(text="", name=None):
    widget = QLabel(text)
    widget.setTextFormat(Qt.TextFormat.PlainText)
    widget.setWordWrap(True)
    if name:
        widget.setObjectName(name)
    return widget


def button(text, handler, primary=False):
    widget = QPushButton(text)
    widget.clicked.connect(handler)
    if primary:
        widget.setObjectName("primary")
    return widget


def row(*widgets):
    layout = QHBoxLayout()
    for widget in widgets:
        layout.addWidget(widget)
    return layout


class Card(QFrame):
    reveal = Signal()
    known = Signal()
    again = Signal()

    def __init__(self):
        super().__init__()
        self.setObjectName("card")
        layout = QVBoxLayout(self)
        layout.setContentsMargins(22, 22, 22, 22)
        layout.setSpacing(12)
        self.tag = label("HATIRLAMA KARTIN")
        self.term = label("Bir kalıp, yeni bir cümle.", "term")
        self.meaning = label("Başlamak için Hızlı tekrar'ı aç.", "meaning")
        self.explanation = label()
        self.example = label()
        self.translation = label()
        self.quote = label()
        for item in (self.tag, self.term, self.meaning, self.explanation, self.example, self.translation, self.quote):
            layout.addWidget(item)
        self.reveal_button = button("Anlamı göster", self.reveal.emit)
        self.again_button = button("Tekrar", self.again.emit)
        self.known_button = button("Biliyorum ✓", self.known.emit)
        layout.addLayout(row(self.reveal_button, self.again_button, self.known_button))
        self.update_word(None, False, "")

    def update_word(self, word: Word | None, revealed: bool, quote: str):
        for item in (self.reveal_button, self.again_button, self.known_button):
            item.setEnabled(word is not None)
        self.term.setText(word.term if word else "Bir kalıp, yeni bir cümle.")
        if word is None:
            self.meaning.setText("Hızlı tekrar ile başla veya film penceresini seç.")
        else:
            self.meaning.setText((word.meaning or "Türkçe anlam henüz eklenmedi.") if revealed else "Türkçesi aklına geliyor mu?")
        self.explanation.setText((word.explanation or "Açıklamayı Kelimelerim'den ekleyebilirsin.") if word and revealed else "")
        self.example.setText(word.example if word and revealed else "")
        self.translation.setText(word.translation if word and revealed else "")
        self.quote.setText(f'Filmde: “{quote[:500]}”' if word and quote else "")
        self.reveal_button.setText("Anlamı gizle" if revealed else "Anlamı göster")


class FloatingCard(QWidget):
    def __init__(self):
        super().__init__(None, Qt.WindowType.Tool | Qt.WindowType.WindowStaysOnTopHint)
        self.setWindowTitle("Kalıp Pusulası · Kart")
        self.resize(410, 430)
        layout = QVBoxLayout(self)
        self.card = Card()
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setWidget(self.card)
        layout.addWidget(scroll)
        layout.addWidget(label("Pencereyi başlığından sürükleyebilirsin.", "subtitle"))


class MainWindow(QMainWindow):
    work_requested = Signal(int, str, object)

    def __init__(self, store: Store):
        super().__init__()
        self.store = store
        self.words = store.words()
        self.current: Word | None = None
        self.revealed = True
        self.quote = ""
        self.source = "idle"
        self.matcher = MatchQueue()
        self.deck = RecallDeck()
        self.cues = []
        self.srt_position = 0.0
        self.srt_started = 0.0
        self.srt_playing = False
        self.token = 0
        self.busy = False
        self.last_capture = 0.0
        self.last_readable = 0.0
        self.closing = False
        self.closed_store = False
        self.setWindowTitle("Kalıp Pusulası · Offline")
        self.resize(1100, 840)
        self.build_ui()
        self.floating = FloatingCard()
        for card in (self.card, self.floating.card):
            card.reveal.connect(self.toggle_answer)
            card.known.connect(self.mark_known)
            card.again.connect(self.repeat_current)
        self.thread = QThread(self)
        self.worker = CaptureWorker()
        self.worker.moveToThread(self.thread)
        self.work_requested.connect(self.worker.execute)
        self.worker.completed.connect(self.work_completed)
        self.thread.finished.connect(self.worker.deleteLater)
        self.thread.finished.connect(self.finish_close)
        self.thread.start()
        self.timer = QTimer(self)
        self.timer.setInterval(200)
        self.timer.timeout.connect(self.tick)
        self.timer.start()
        self.auto = QTimer(self)
        self.auto.timeout.connect(self.next_card)
        self.answer_timer = QTimer(self)
        self.answer_timer.setSingleShot(True)
        self.answer_timer.timeout.connect(self.reveal_answer)
        self.refresh_words()

    def build_ui(self):
        root = QWidget()
        outer = QVBoxLayout(root)
        outer.setContentsMargins(25, 22, 25, 22)
        outer.setSpacing(15)
        outer.addWidget(label("Kalıp Pusulası", "title"))
        self.summary = label("İzle · Fark et · Hatırla", "subtitle")
        outer.addWidget(self.summary)
        columns = QHBoxLayout()
        self.tabs = QTabWidget()
        self.tabs.addTab(self.build_watch(), "Filmle tekrar")
        self.tabs.addTab(self.build_practice(), "Hızlı tekrar")
        self.tabs.addTab(self.build_vocabulary(), "Kelimelerim")
        self.tabs.addTab(self.build_subtitles(), "Altyazı dosyası")
        self.tabs.currentChanged.connect(self.tab_changed)
        columns.addWidget(self.tabs, 3)
        right = QVBoxLayout()
        right.addWidget(button("Üstte küçük pencereyi aç", self.show_floating))
        self.card = Card()
        scroller = QScrollArea()
        scroller.setWidgetResizable(True)
        scroller.setWidget(self.card)
        right.addWidget(scroller, 1)
        self.tip = label("Bir cümle de sen kur: Despite feeling tired, I studied English.", "subtitle")
        right.addWidget(self.tip)
        columns.addLayout(right, 2)
        outer.addLayout(columns, 1)
        outer.addWidget(label("Offline • Ses kaydı yok • Görüntü dosyası yok • Kelimeler yalnızca bu bilgisayarda", "subtitle"))
        self.setCentralWidget(root)

    def build_watch(self):
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.addWidget(label("Apple TV'de İngilizce altyazıyı aç. İlk denemede pencere modunu kullan.", "subtitle"))
        self.refresh_button = button("1. Pencereleri bul / yenile", self.list_windows, True)
        layout.addWidget(self.refresh_button)
        self.windows = QComboBox()
        self.windows.currentIndexChanged.connect(self.window_changed)
        layout.addWidget(self.windows)
        self.start_button = button("2. Takibi başlat", self.start_capture, True)
        self.stop_button = button("Durdur", self.stop_capture)
        self.stop_button.setEnabled(False)
        layout.addLayout(row(self.start_button, self.stop_button))
        self.crop_label = label("Altyazı alanı: pencerenin alt %35'i")
        layout.addWidget(self.crop_label)
        self.crop = QSlider(Qt.Orientation.Horizontal)
        self.crop.setRange(0, 90)
        self.crop.setValue(65)
        self.crop.valueChanged.connect(self.crop_changed)
        layout.addWidget(self.crop)
        layout.addWidget(label("Önizlemede iki altyazı satırı da görünmeli. Gerekirse sürgüyü sola çek.", "subtitle"))
        self.preview = label("Önizleme burada görünecek.")
        self.preview.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.preview.setMinimumHeight(110)
        self.preview.setMaximumHeight(190)
        layout.addWidget(self.preview)
        self.read_text = label("Okunan metin: —", "subtitle")
        layout.addWidget(self.read_text)
        self.capture_status = label("İlk kullanımda Mac ekran kaydı izni ister. Görüntüler cihazında işlenir.", "status")
        layout.addWidget(self.capture_status)
        layout.addWidget(label("Siyah önizleme içerik korumasından kaynaklanabilir. Bu durumda Altyazı dosyası sekmesini kullan.", "subtitle"))
        layout.addStretch()
        return page

    def build_practice(self):
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.addWidget(label("Önce hatırla, sonra cevabı aç. Kalıbı kullanarak sesli bir cümle kur.", "subtitle"))
        layout.addWidget(button("Bir kart getir", self.next_card, True))
        self.auto_button = button("Otomatik tekrar", self.toggle_auto)
        layout.addWidget(self.auto_button)
        layout.addWidget(label("Her kart için süre (saniye)"))
        self.pace = QSpinBox()
        self.pace.setRange(6, 60)
        self.pace.setValue(12)
        self.pace.valueChanged.connect(self.change_pace)
        layout.addWidget(self.pace)
        self.practice_status = label("Otomatik modda cevap, sürenin yarısında açılır. Biliyorum dediğin kartlar tekrar listesinden çıkar.", "status")
        layout.addWidget(self.practice_status)
        layout.addStretch()
        return page

    def build_vocabulary(self):
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.addWidget(label("Her satıra: kalıp | Türkçesi | açıklama | örnek | örneğin Türkçesi", "subtitle"))
        self.bulk = QPlainTextEdit()
        self.bulk.setPlaceholderText("in spite of | …-e rağmen | Ardından isim veya -ing gelir. | In spite of the rain, I went out. | Yağmura rağmen dışarı çıktım.")
        self.bulk.setMaximumHeight(120)
        layout.addWidget(self.bulk)
        layout.addWidget(button("Ekle / dolu alanları güncelle", self.add_words, True))
        self.search = QLineEdit()
        self.search.setPlaceholderText("Kalıp veya Türkçe anlam ara…")
        self.search.textChanged.connect(self.render_table)
        layout.addWidget(self.search)
        self.table = QTableWidget(0, 3)
        self.table.setHorizontalHeaderLabels(["Kalıp", "Türkçesi", "Durum"])
        self.table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)
        self.table.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        self.table.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeMode.ResizeToContents)
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.itemSelectionChanged.connect(self.preview_selected)
        layout.addWidget(self.table, 1)
        layout.addLayout(row(button("Düzenle", self.edit_selected), button("Biliyorum / geri al", self.toggle_selected), button("Sil", self.delete_selected)))
        layout.addLayout(row(button("Yedek indir", self.export_words), button("Yedek yükle", self.import_words)))
        self.word_status = label("Yeni kelimelere otomatik çeviri yapılmaz. Türkçesini ve örneğini ekleyebilirsin.", "status")
        layout.addWidget(self.word_status)
        return page

    def build_subtitles(self):
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.addWidget(label("Ekran okunamıyorsa filme uygun İngilizce SRT/VTT dosyasını seç. İnternet veya ekran izni gerekmez.", "subtitle"))
        layout.addWidget(button("Altyazı dosyası seç", self.load_subtitles, True))
        self.srt_status = label("Denemek için proje klasöründeki demo.srt dosyasını açabilirsin.", "status")
        layout.addWidget(self.srt_status)
        layout.addWidget(label("Apple TV'de görünen süre"))
        self.time_input = QLineEdit("00:00:00")
        layout.addLayout(row(self.time_input, button("Süreyi eşle", self.sync_subtitles)))
        self.srt_button = button("Başlat", self.toggle_srt, True)
        self.srt_button.setEnabled(False)
        layout.addWidget(self.srt_button)
        self.clock = label("00:00:00", "title")
        self.clock.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addLayout(row(button("−5 sn", lambda: self.seek(self.position() - 5)), self.clock, button("+5 sn", lambda: self.seek(self.position() + 5))))
        layout.addWidget(label("Bu mod Apple TV'yi kontrol etmez. Filmde duraklatma veya ileri sarma yapınca buradaki saati de eşle.", "subtitle"))
        layout.addStretch()
        return page

    def show_floating(self):
        self.render_card()
        self.floating.show()
        self.floating.raise_()

    def render_card(self):
        self.card.update_word(self.current, self.revealed, self.quote)
        self.floating.card.update_word(self.current, self.revealed, self.quote)

    def display(self, word: Word, quote="", revealed=True):
        self.current, self.quote, self.revealed = word, quote, revealed
        try:
            self.store.mark_seen(word.id)
        except Exception as error:
            self.warning(str(error))
        self.render_card()
        self.refresh_summary()

    def refresh_summary(self):
        active = sum(not word.known for word in self.words)
        self.summary.setText(f"{active} aktif kalıp · Bugün {self.store.today_count()} farklı kalıpla karşılaştın")

    def refresh_words(self):
        self.words = self.store.words()
        if self.current:
            self.current = next((w for w in self.words if w.id == self.current.id), None)
        self.matcher.reset()
        self.render_table()
        self.refresh_summary()
        self.render_card()

    def toggle_answer(self):
        self.answer_timer.stop()
        self.revealed = not self.revealed
        self.render_card()

    def reveal_answer(self):
        self.revealed = True
        self.render_card()

    def mark_known(self):
        if self.current is None:
            return
        try:
            self.store.set_known(self.current.id, True)
            self.refresh_words()
            if self.source == "practice":
                self.next_card()
            else:
                self.current = None
                self.render_card()
        except Exception as error:
            self.warning(str(error))

    def repeat_current(self):
        if self.current is None:
            return
        if self.source == "practice":
            self.deck.again(self.current.id)
            self.next_card()
        else:
            self.tip.setText("Bu kart aktif kaldı; filmde yeniden karşılaştığında tekrar gösterilecek.")

    def stop_auto(self):
        self.auto.stop()
        self.answer_timer.stop()
        self.auto_button.setText("Otomatik tekrar")

    def next_card(self):
        self.stop_capture()
        self.pause_srt()
        self.source = "practice"
        self.answer_timer.stop()
        word = self.deck.next(self.words)
        if word is None:
            self.stop_auto()
            self.current = None
            self.render_card()
            self.practice_status.setText("Aktif kart kalmadı. Kelimelerim'den istediğin kartı geri alabilirsin.")
            return
        self.display(word, revealed=False)
        if self.auto.isActive():
            self.answer_timer.start(self.pace.value() * 500)

    def toggle_auto(self):
        if self.auto.isActive():
            self.stop_auto()
        else:
            self.auto.start(self.pace.value() * 1000)
            self.auto_button.setText("Tekrarı durdur")
            self.next_card()

    def change_pace(self):
        if self.auto.isActive():
            self.auto.start(self.pace.value() * 1000)
            self.next_card()

    def tab_changed(self, _index):
        if not hasattr(self, "auto"):
            return
        self.stop_auto()
        self.stop_capture()
        self.pause_srt()
        self.source = "idle"
        self.matcher.reset()

    def selected_word(self):
        index = self.table.currentRow()
        item = self.table.item(index, 0)
        if item is None:
            return None
        return next((w for w in self.words if w.id == item.data(Qt.ItemDataRole.UserRole)), None)

    def render_table(self):
        self.table.blockSignals(True)
        needle = normalize(self.search.text())
        words = [word for word in self.words if needle in normalize(word.term + " " + word.meaning)]
        self.table.setRowCount(len(words))
        for index, word in enumerate(words):
            for column, text in enumerate((word.term, word.meaning, "Biliniyor" if word.known else "Tekrar")):
                item = QTableWidgetItem(text)
                item.setData(Qt.ItemDataRole.UserRole, word.id)
                self.table.setItem(index, column, item)
        self.table.blockSignals(False)

    def preview_selected(self):
        word = self.selected_word()
        if word:
            self.current, self.quote, self.revealed = word, "", True
            self.render_card()

    def edit_selected(self):
        word = self.selected_word()
        if word:
            self.bulk.setPlainText(" | ".join([word.term, word.meaning, word.explanation, word.example, word.translation, "; ".join(word.aliases)]))
            self.bulk.setFocus()
            self.word_status.setText("Dolu alanlar güncellenir. Boş bıraktığın alanlar korunur.")

    def add_words(self):
        try:
            words = parse_bulk(self.bulk.toPlainText())
            self.store.upsert(words)
            self.bulk.clear()
            self.refresh_words()
            self.word_status.setText(f"{len(words)} satır kaydedildi.")
        except Exception as error:
            self.warning(str(error))

    def toggle_selected(self):
        word = self.selected_word()
        if word:
            try:
                self.store.set_known(word.id, not word.known)
                self.refresh_words()
            except Exception as error:
                self.warning(str(error))

    def delete_selected(self):
        word = self.selected_word()
        if word and QMessageBox.question(self, "Kartı sil", f'“{word.term}” silinsin mi?') == QMessageBox.StandardButton.Yes:
            try:
                self.store.delete(word.id)
                self.refresh_words()
            except Exception as error:
                self.warning(str(error))

    def export_words(self):
        path, _ = QFileDialog.getSaveFileName(self, "Kelimeleri yedekle", "kaliplarim.json", "JSON (*.json)")
        if path:
            try:
                self.store.export_json(Path(path))
                self.word_status.setText("Yedek kaydedildi.")
            except Exception as error:
                self.warning(str(error))

    def import_words(self):
        path, _ = QFileDialog.getOpenFileName(self, "Kelimeleri yükle", "", "JSON (*.json)")
        if path:
            try:
                count = self.store.import_json(Path(path))
                self.refresh_words()
                self.word_status.setText(f"{count} kart birleştirildi. Aynı kalıpların bilgileri yedekten güncellendi.")
            except Exception as error:
                self.warning(str(error))

    def warning(self, message):
        QMessageBox.warning(self, "Kalıp Pusulası", message)

    def list_windows(self):
        if self.busy:
            self.capture_status.setText("Önceki ekran isteği tamamlanıyor; birkaç saniye sonra yeniden dene.")
            return
        self.stop_capture()
        try:
            from .mac_capture import request_screen_permission
            if not request_screen_permission():
                self.capture_status.setText("Sistem Ayarları → Gizlilik ve Güvenlik → Ekran Kaydı bölümünde PyCharm/Python'a izin ver. Gerekirse PyCharm'ı kapatıp aç.")
                return
        except Exception as error:
            self.capture_status.setText(str(error))
            return
        self.busy = True
        self.refresh_button.setEnabled(False)
        self.capture_status.setText("Açık pencereler aranıyor…")
        self.work_requested.emit(self.token, "windows", None)

    def window_changed(self):
        self.stop_capture()

    def crop_changed(self, value):
        self.crop_label.setText(f"Altyazı alanı: pencerenin alt %{100 - value}'i")
        self.last_readable = time.monotonic()
        self.matcher.reset()
        # Invalidate a pending result from the previous crop.
        self.token += 1

    def start_capture(self):
        if self.windows.currentData() is None:
            self.capture_status.setText("Önce Pencereleri bul düğmesine bas ve Apple TV penceresini seç.")
            return
        self.stop_auto()
        self.pause_srt()
        self.token += 1
        self.source = "capture"
        self.matcher.reset()
        self.last_readable = time.monotonic()
        self.last_capture = 0
        self.start_button.setEnabled(False)
        self.stop_button.setEnabled(True)
        self.capture_status.setText("Takip açık. İlk altyazı bekleniyor…")

    def stop_capture(self):
        if self.source == "capture":
            self.token += 1
            self.source = "idle"
            self.matcher.reset()
            self.capture_status.setText("Ekran takibi durduruldu.")
            self.preview.clear()
            self.preview.setText("Takip durduruldu; görüntü önizlemesi temizlendi.")
            self.read_text.setText("Okunan metin: —")
            self.quote = ""
            if hasattr(self, "floating"):
                self.render_card()
        self.start_button.setEnabled(True)
        self.stop_button.setEnabled(False)

    @Slot(int, str, object, str)
    def work_completed(self, token, operation, result, error):
        self.busy = False
        self.refresh_button.setEnabled(True)
        if self.closing or token != self.token:
            return
        if error:
            self.stop_capture()
            self.capture_status.setText(error)
            return
        if operation == "windows":
            self.windows.blockSignals(True)
            self.windows.clear()
            for window in result:
                self.windows.addItem(window["label"], window["id"])
            self.windows.blockSignals(False)
            self.capture_status.setText("Apple TV penceresini seçip Takibi başlat'a bas." if result else "Pencere bulunamadı. Apple TV'yi görünür biçimde açıp yeniden dene.")
            return
        text, png_bytes = result
        pixmap = QPixmap()
        pixmap.loadFromData(png_bytes, "PNG")
        self.preview.setPixmap(pixmap.scaled(max(100, self.preview.width()), 180,
                              Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation))
        self.read_text.setText("Okunan metin: " + (text[:500] or "—"))
        now = time.monotonic()
        if text.strip():
            self.last_readable = now
            self.capture_status.setText("Takip açık · Eşleşen kalıplar kart olarak gösterilir.")
        self.matcher.feed(text, self.words, now)

    def position(self):
        return self.srt_position + (time.monotonic() - self.srt_started if self.srt_playing else 0)

    def pause_srt(self):
        self.srt_position = self.position()
        self.srt_playing = False
        self.srt_button.setText("Başlat")

    def seek(self, value):
        self.srt_position = max(0, value)
        self.srt_started = time.monotonic()
        self.matcher.reset()
        self.clock.setText(format_time(self.position()))

    def load_subtitles(self):
        path, _ = QFileDialog.getOpenFileName(self, "İngilizce altyazı seç", "", "Altyazı (*.srt *.vtt)")
        if path:
            self.open_subtitle_path(Path(path))

    def open_subtitle_path(self, path: Path):
        try:
            if path.stat().st_size > 15_000_000:
                raise ValueError("Altyazı dosyası 15 MB'den küçük olmalı.")
            try:
                content = path.read_text(encoding="utf-8-sig")
            except UnicodeDecodeError:
                content = path.read_text(encoding="cp1252")
            cues = parse_subtitles(content)
            if not cues:
                raise ValueError("Geçerli altyazı satırı bulunamadı. SRT veya VTT dosyası seç.")
            self.pause_srt()
            self.cues = cues
            self.seek(0)
            self.srt_button.setEnabled(True)
            self.srt_status.setText(f"{path.name} · {len(cues)} satır. Filmdeki süreyi eşle ve birlikte başlat.")
        except Exception as error:
            self.warning(str(error))

    def sync_subtitles(self):
        try:
            self.seek(parse_time(self.time_input.text()))
        except ValueError as error:
            self.warning(str(error))

    def toggle_srt(self):
        if self.srt_playing:
            self.pause_srt()
            return
        if not self.cues:
            return
        self.stop_capture()
        self.stop_auto()
        self.source = "srt"
        self.srt_started = time.monotonic()
        self.srt_playing = True
        self.srt_button.setText("Duraklat")

    def tick(self):
        now = time.monotonic()
        if self.source == "capture":
            if not self.busy and now - self.last_capture >= 1.5:
                self.busy = True
                self.last_capture = now
                self.work_requested.emit(self.token, "capture", (self.windows.currentData(), self.crop.value() / 100))
            if now - self.last_readable > 18:
                self.capture_status.setText("18 saniyedir yazı okunamadı. İngilizce altyazıyı ve alan ayarını kontrol et. Önizleme siyahsa içerik korumalı olabilir; SRT seçeneğini kullan.")
        if self.source == "srt" and self.srt_playing:
            position = self.position()
            self.clock.setText(format_time(position))
            text = " ".join(cue.text for cue in self.cues if cue.start <= position < cue.end)
            self.matcher.feed(text, self.words, now)
            if self.cues and position > max(cue.end for cue in self.cues) + 1:
                self.pause_srt()
                self.srt_status.setText("Altyazının sonuna geldin.")
        if self.source == "capture" or (self.source == "srt" and self.srt_playing):
            match = self.matcher.pop(now, {word.id for word in self.words if not word.known})
            if match:
                self.display(match[0], match[1])

    def closeEvent(self, event):
        if self.thread.isRunning():
            self.closing = True
            self.token += 1
            self.stop_capture()
            self.stop_auto()
            self.timer.stop()
            self.floating.hide()
            self.setEnabled(False)
            self.capture_status.setText("Ekran isteği tamamlanıyor; uygulama kapanacak…")
            self.thread.requestInterruption()
            self.thread.quit()
            event.ignore()
            return
        if not self.closed_store:
            self.store.close()
            self.closed_store = True
        self.floating.close()
        event.accept()

    def finish_close(self):
        if self.closing:
            self.close()


def run() -> int:
    app = QApplication(sys.argv)
    app.setApplicationName("Kalıp Pusulası")
    app.setOrganizationName("KalipPusulasi")
    app.setStyle("Fusion")
    app.setFont(QFont("Arial", 12))
    app.setStyleSheet(STYLE)
    try:
        store = Store()
    except Exception as error:
        QMessageBox.critical(None, "Yerel kayıt açılamadı", str(error))
        return 1
    window = MainWindow(store)
    window.show()
    return app.exec()
