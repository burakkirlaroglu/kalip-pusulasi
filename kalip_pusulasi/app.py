from __future__ import annotations

from .ai_analysis import NullAiAnalyzer
from .contexts_window import ContextWindow

import html
import sys
import time
from pathlib import Path

from dotenv import load_dotenv
from PySide6.QtCore import QObject, QThread, QTimer, Qt, Signal, Slot
from PySide6.QtGui import QFont, QPixmap
from PySide6.QtWidgets import (
    QAbstractItemView,
    QApplication,
    QCheckBox,
    QComboBox,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QHeaderView,
    QLineEdit,
    QMainWindow,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QSlider,
    QSpinBox,
    QSplitter,
    QTabWidget,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from .ai_providers import (
    AIAnalysisService,
    AIAnalysisWorker,
    AIProviderError,
    CONTEXT_PROMPT_VERSION,
    ContextAnalysisRequest,
    compute_cache_key,
    result_from_cache,
)
from .core import (
    FAMILY_ROLES,
    RecallDeck,
    Word,
    format_time,
    normalize,
    parse_bulk,
    parse_subtitles,
    parse_time,
    text_key,
)
from .occurrence_tracker import OccurrenceTracker, find_matches
from .storage import Store
from .study_mode import StudyModeWindow
from .vocabulary_lab import VocabularyLabTab
from .widgets import Card, button, label, row
from .worker import CaptureWorker


def format_word_family(word_family: dict) -> str:
    parts = [
        f"{role}: {word_family[role]['term']}"
        for role in FAMILY_ROLES
        if word_family.get(role)
    ]
    return "Kelime ailesi — " + ", ".join(parts) if parts else ""


STYLE = """
QWidget {
    background: #171c22;
    color: #f3f4f6;
    font-size: 14px;
}
QLabel { background: transparent; }
QLabel#title { font-size: 29px; font-weight: 700; }
QLabel#subtitle, QLabel#status { color: #c0c7d0; }

QPushButton {
    background: #303b48;
    border: 1px solid #566577;
    border-radius: 8px;
    padding: 10px 14px;
}
QPushButton:hover { border-color: #f6c85f; }
QPushButton:disabled { color: #8190a0; border-color: #46515f; }
QPushButton#primary {
    background: #f6c85f;
    color: #171c22;
    font-weight: 600;
}

QLineEdit, QPlainTextEdit, QComboBox, QSpinBox {
    background: #222a33;
    border: 1px solid #566577;
    border-radius: 7px;
    padding: 8px;
    selection-background-color: #68552b;
}
QTabWidget::pane { border: 0; }
QTabBar::tab {
    background: #303b48;
    padding: 11px 13px;
    margin-right: 4px;
    border-radius: 7px;
}
QTabBar::tab:selected { background: #f6c85f; color: #171c22; }

QTableWidget {
    background: #222a33;
    gridline-color: #46515f;
    border: 1px solid #46515f;
}
QHeaderView::section {
    background: #303b48;
    padding: 8px;
    border: 0;
}
QSlider::groove:horizontal { height: 6px; background: #46515f; }
QSlider::handle:horizontal {
    background: #f6c85f;
    width: 17px;
    margin: -6px 0;
    border-radius: 8px;
}
QScrollArea { border: 0; }

QFrame#card { background: #222a33; border-radius: 14px; }
QFrame#card QLabel { background: transparent; color: #f3f4f6; }
QFrame#card QLabel#term {
    color: #f6c85f;
    font-size: 28px;
    font-weight: 700;
}
QFrame#card QLabel#meaning { font-size: 19px; font-weight: 600; }
QFrame#card QPushButton { padding: 8px; }

QLabel#liveSubtitle {
    background: #171c22;
    color: #f3f4f6;
    font-size: 24px;
    padding: 12px;
}
QScrollArea#subtitleArea {
    background: #171c22;
    border: 1px solid #566577;
    border-radius: 8px;
}

QWidget#sidebar { background: #1b2027; border-right: 1px solid #46515f; }
QLabel#sidebarGroup {
    color: #6b7684;
    font-size: 11px;
    font-weight: 700;
    letter-spacing: 1px;
    padding: 6px 2px 2px;
}
QPushButton#navItem {
    text-align: left;
    background: transparent;
    border: 1px solid transparent;
    border-radius: 8px;
    padding: 9px 10px;
}
QPushButton#navItem:hover { border-color: #566577; }
QPushButton#navItem:checked {
    background: #f6c85f;
    color: #171c22;
    font-weight: 600;
}
QPushButton#advancedToggle {
    text-align: left;
    background: transparent;
    border: 1px dashed #46515f;
    color: #f6c85f;
}

QFrame#queuePreview {
    background: #222a33;
    border: 1px solid #46515f;
    border-radius: 9px;
}
QFrame#queuePreview QLabel {
    background: transparent;
    border: 0;
    padding: 0;
}
QLabel#queueTerm { color: #f6c85f; font-size: 19px; font-weight: 700; }
QLabel#queueMeaning { color: #f3f4f6; font-size: 16px; }
QLabel#queueExplanation { color: #c0c7d0; font-size: 14px; }
QSplitter::handle:vertical { background: #46515f; height: 6px; }
"""


def shortened(text, limit):
    text = " ".join(text.split())
    return text if len(text) <= limit else text[:limit - 1].rstrip() + "…"


def highlighted_subtitle(text, words):
    parts = []
    cursor = 0

    for match in find_matches(text, words):
        parts.append(html.escape(text[cursor:match.start]))
        parts.append(
            '<span style="color:#f6c85f; font-weight:700;">'
            + html.escape(text[match.start:match.end])
            + "</span>"
        )
        cursor = match.end

    parts.append(html.escape(text[cursor:]))
    return "".join(parts).replace("\n", "<br>")


def subtitle_panel():
    text = label()
    text.setObjectName("liveSubtitle")
    text.setTextFormat(Qt.TextFormat.RichText)
    text.setAlignment(Qt.AlignmentFlag.AlignCenter)
    text.setTextInteractionFlags(
        Qt.TextInteractionFlag.TextSelectableByMouse
    )

    area = QScrollArea()
    area.setObjectName("subtitleArea")
    area.setWidgetResizable(True)
    area.setMinimumHeight(115)
    area.setMaximumHeight(190)
    area.setWidget(text)
    return area, text


class QueuePreview(QFrame):
    def __init__(self):
        super().__init__()
        self.setObjectName("queuePreview")

        layout = QVBoxLayout(self)
        layout.setContentsMargins(12, 10, 12, 10)
        layout.setSpacing(5)

        self.term = label("", "queueTerm")
        self.meaning = label("", "queueMeaning")
        self.explanation = label("", "queueExplanation")

        for widget in (self.term, self.meaning, self.explanation):
            widget.setTextInteractionFlags(
                Qt.TextInteractionFlag.TextSelectableByMouse
            )
            layout.addWidget(widget)

        self.setSizePolicy(
            QSizePolicy.Policy.Expanding,
            QSizePolicy.Policy.Preferred,
        )

    def show_word(self, number, word):
        self.term.setText(f"{number}. {word.term}")
        self.meaning.setText(
            shortened(word.meaning, 110) or "Türkçe anlam eklenmemiş."
        )
        self.meaning.setToolTip(word.meaning)
        self.explanation.setText(shortened(word.explanation, 140))
        self.explanation.setToolTip(word.explanation)
        self.explanation.setVisible(bool(word.explanation.strip()))
        self.show()


class FloatingCard(QWidget):
    def __init__(self):
        super().__init__(
            None,
            Qt.WindowType.Tool | Qt.WindowType.WindowStaysOnTopHint,
        )
        self.setWindowTitle(
            "Kalıp Pusulası · Altyazı ve sıradaki 3 kart"
        )
        layout = QVBoxLayout(self)

        area, self.subtitle = subtitle_panel()
        area.setMaximumHeight(155)
        layout.addWidget(area)

        self.card = Card()
        current_scroll = QScrollArea()
        current_scroll.setWidgetResizable(True)
        current_scroll.setWidget(self.card)
        current_scroll.setMinimumHeight(160)

        panel = QWidget()
        panel.setMinimumHeight(160)
        panel_layout = QVBoxLayout(panel)
        panel_layout.setContentsMargins(0, 6, 0, 0)
        panel_layout.setSpacing(8)

        self.queue_title = label("", "queueTerm")
        self.queue_empty = label(
            "Yeni eşleşmeler geldikçe sıradaki kartlar burada görünecek.",
            "queueExplanation",
        )
        panel_layout.addWidget(self.queue_title)
        panel_layout.addWidget(self.queue_empty)

        body = QWidget()
        body_layout = QVBoxLayout(body)
        body_layout.setContentsMargins(0, 0, 4, 0)
        body_layout.setSpacing(8)

        self.previews = [QueuePreview() for _ in range(3)]
        for preview in self.previews:
            body_layout.addWidget(preview)
            preview.hide()
        body_layout.addStretch(1)

        queue_scroll = QScrollArea()
        queue_scroll.setWidgetResizable(True)
        queue_scroll.setHorizontalScrollBarPolicy(
            Qt.ScrollBarPolicy.ScrollBarAlwaysOff
        )
        queue_scroll.setWidget(body)
        panel_layout.addWidget(queue_scroll, 1)

        self.splitter = QSplitter(Qt.Orientation.Vertical)
        self.splitter.setChildrenCollapsible(False)
        self.splitter.addWidget(current_scroll)
        self.splitter.addWidget(panel)
        self.splitter.setStretchFactor(0, 1)
        self.splitter.setStretchFactor(1, 1)
        layout.addWidget(self.splitter, 1)
        layout.addWidget(
            label("Pencereyi başlığından sürükleyebilirsin.", "subtitle")
        )

        available = self.screen().availableGeometry()
        self.resize(
            min(680, available.width() - 40),
            min(940, available.height() - 60),
        )
        self.splitter.setSizes([300, 380])


class CaptureResultReceiver(QObject):
    """Arka plan sonucunu GUI iş parçacığında karşılar."""

    def __init__(self, window):
        super().__init__(window)
        self.window = window

    @Slot(int, str, object, str)
    def receive(self, token, operation, result, error):
        self.window.work_completed(token, operation, result, error)


class MainWindow(QMainWindow):
    work_requested = Signal(int, str, object)

    def __init__(self, store: Store):
        super().__init__()

        self.store = store
        self.words = store.words()
        self.matcher = OccurrenceTracker(store, dwell=12)
        self.deck = RecallDeck()
        self.ai_analyzer = NullAiAnalyzer()
        self.ai_service = AIAnalysisService()
        self._ai_in_flight = False
        self._ai_thread = None
        self._ai_worker = None
        self._ai_pending = None
        self._last_context_request = None

        self.current = None
        self.revealed = True
        self.quote = ""
        self.live_text = ""
        self._previous_live_text = ""
        self.source = "idle"
        self._preview_state = None

        self.cues = []
        self.subtitle_source_id = None
        self.srt_position = 0.0
        self.srt_started = 0.0
        self.srt_playing = False
        self._srt_processed = set()
        self._srt_scan_at = None
        self._srt_finished = False

        self.token = 0
        self.busy = False
        self.last_capture = 0.0
        self.last_readable = 0.0
        self.closing = False
        self.closed_store = False

        self.setWindowTitle("Kalıp Pusulası · Offline")
        self.resize(1260, 860)
        self.build_ui()
        self.floating = FloatingCard()
        self.study_window = StudyModeWindow(self)
        self.study_window.next_requested.connect(self.study_mode_next)
        self.study_window.known_requested.connect(self.study_mode_known)
        self.study_window.provider_changed.connect(self.on_ai_provider_changed)
        self.study_window.analyze_requested.connect(self.on_ai_analyze_requested)
        self.study_window.refresh_provider_status(
            self.ai_service.all_statuses(),
            self.store.get_setting("ai_provider", "ollama"),
        )

        for card in (self.card, self.floating.card):
            card.reveal.connect(self.toggle_answer)
            card.known.connect(self.mark_known)
            card.again.connect(self.repeat_current)

        self.auto = QTimer(self)
        self.auto.timeout.connect(self.next_card)

        self.answer_timer = QTimer(self)
        self.answer_timer.setSingleShot(True)
        self.answer_timer.timeout.connect(self.reveal_answer)

        self.thread = QThread(self)
        self.worker = CaptureWorker()
        self.worker.moveToThread(self.thread)
        self._capture_receiver = CaptureResultReceiver(self)

        self.work_requested.connect(
            self.worker.execute,
            Qt.ConnectionType.QueuedConnection,
        )
        self.worker.completed.connect(
            self._capture_receiver.receive,
            Qt.ConnectionType.QueuedConnection,
        )
        self.thread.finished.connect(self.worker.deleteLater)
        self.thread.finished.connect(self.finish_close)

        self.timer = QTimer(self)
        self.timer.setInterval(200)
        self.timer.timeout.connect(self.tick)

        self.refresh_words()
        self.thread.start()
        self.timer.start()

    def build_ui(self):
        root = QWidget()
        outer = QVBoxLayout(root)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)

        top_bar = QHBoxLayout()
        top_bar.setContentsMargins(25, 18, 25, 14)
        top_bar.addWidget(label("Kalıp Pusulası", "title"))
        top_bar.addStretch(1)
        self.summary = label("", "subtitle")
        top_bar.addWidget(self.summary)
        outer.addLayout(top_bar)

        shell = QHBoxLayout()
        shell.setContentsMargins(0, 0, 0, 0)
        shell.setSpacing(0)
        shell.addWidget(self.build_sidebar())

        content = QWidget()
        content_layout = QVBoxLayout(content)
        content_layout.setContentsMargins(20, 10, 25, 18)
        content_layout.setSpacing(12)

        area, self.large_subtitle = subtitle_panel()
        self.subtitle_area_widget = area
        content_layout.addWidget(area)

        columns = QHBoxLayout()
        self.tabs = QTabWidget()
        # The sidebar replaces the visible tab strip, but QTabWidget itself
        # stays the real page-switching mechanism (setCurrentIndex/tabText/
        # currentChanged), so existing index-based navigation keeps working.
        self.tabs.tabBar().setVisible(False)
        self.tabs.addTab(self.build_watch(), "Filmle tekrar")
        self.tabs.addTab(self.build_practice(), "Hızlı tekrar")
        self.tabs.addTab(self.build_vocabulary(), "Kelimelerim")
        self.tabs.addTab(self.build_subtitles(), "Altyazı dosyası")
        self.vocabulary_lab = VocabularyLabTab(self.store)
        self.tabs.addTab(self.vocabulary_lab, "Kelime Laboratuvarı")
        self.tabs.currentChanged.connect(self.tab_changed)
        columns.addWidget(self.tabs, 3)

        self.side_panel = QWidget()
        self.side_panel.setObjectName("sidePanel")
        side_layout = QVBoxLayout(self.side_panel)
        side_layout.setContentsMargins(0, 0, 0, 0)
        side_layout.addWidget(
            button("Üstte küçük pencereyi aç", self.show_floating)
        )

        self.card = Card()
        self.card_scroll = QScrollArea()
        self.card_scroll.setWidgetResizable(True)
        self.card_scroll.setWidget(self.card)
        self.card_scroll.setMaximumWidth(640)

        # The single shared Card widget is reparented between this slot and
        # Hızlı Tekrar's own slot on tab change (see _sync_contextual_panels)
        # rather than duplicated, so render_card() keeps updating one object.
        self.side_card_slot = QVBoxLayout()
        side_layout.addLayout(self.side_card_slot, 1)

        self.family_label = label("", "subtitle")
        self.family_label.setVisible(False)
        self.side_family_slot = QVBoxLayout()
        side_layout.addLayout(self.side_family_slot)

        self.tip = label(
            "Bir cümle de sen kur: Despite feeling tired, I studied English.",
            "subtitle",
        )
        side_layout.addWidget(self.tip)
        columns.addWidget(self.side_panel, 2)

        content_layout.addLayout(columns, 1)
        shell.addWidget(content, 1)
        outer.addLayout(shell, 1)

        outer.addWidget(
            label(
                "Offline • Ses/görüntü kaydı yok • "
                "Kartlar ve altyazı bağlamları bu bilgisayarda",
                "subtitle",
            )
        )
        self.setCentralWidget(root)

        context_menu = self.menuBar().addMenu("Bağlamlar")
        context_action = context_menu.addAction("Film bağlamlarını aç")
        context_action.triggered.connect(self.show_contexts)

        self._sync_contextual_panels(self.tabs.currentIndex())

    def build_sidebar(self):
        sidebar = QWidget()
        sidebar.setObjectName("sidebar")
        sidebar.setFixedWidth(210)
        layout = QVBoxLayout(sidebar)
        layout.setContentsMargins(10, 18, 10, 18)
        layout.setSpacing(16)

        self._nav_buttons = {}

        def add_group(title, entries):
            layout.addWidget(label(title, "sidebarGroup"))
            for text, index, handler in entries:
                nav_button = QPushButton(text)
                nav_button.setObjectName("navItem")
                if index is not None:
                    nav_button.setCheckable(True)
                    nav_button.clicked.connect(
                        lambda _checked=False, i=index: self.tabs.setCurrentIndex(i)
                    )
                    self._nav_buttons[index] = nav_button
                else:
                    nav_button.clicked.connect(handler)
                layout.addWidget(nav_button)

        add_group("YAKALA", [
            ("Film İzle", 0, None),
            ("Altyazı Dosyası", 3, None),
        ])
        add_group("ANLA", [
            ("Film Bağlamları", None, self.show_contexts),
        ])
        add_group("ALIŞTIR", [
            ("Hızlı Tekrar", 1, None),
            ("Kelime Laboratuvarı", 4, None),
            ("Kelimelerim", 2, None),
        ])

        layout.addStretch(1)
        return sidebar

    def _sync_contextual_panels(self, index):
        """Capture pages (Film İzle / Altyazı Dosyası) keep the shared
        flashcard + family hint in the side panel; Hızlı Tekrar hosts the
        same Card widget as its own primary content; Kelimelerim hosts the
        family hint inline. Reparenting the existing widgets (rather than
        duplicating them) keeps a single source of truth in sync with
        render_card()."""
        self.subtitle_area_widget.setVisible(index in (0, 3))
        self.side_panel.setVisible(index in (0, 3))

        card_target = self.practice_card_slot if index == 1 else self.side_card_slot
        card_target.addWidget(self.card_scroll)

        family_target = self.vocab_family_slot if index == 2 else self.side_family_slot
        family_target.addWidget(self.family_label)

        for position, nav_button in self._nav_buttons.items():
            nav_button.setChecked(position == index)

    def build_watch(self):
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.addWidget(
            label(
                "Apple TV'de İngilizce altyazıyı aç. "
                "İlk denemede pencere modunu kullan.",
                "subtitle",
            )
        )

        self.refresh_button = button(
            "1. Pencereleri bul / yenile", self.list_windows, True
        )
        layout.addWidget(self.refresh_button)

        self.windows = QComboBox()
        self.windows.currentIndexChanged.connect(self.window_changed)
        layout.addWidget(self.windows)

        self.start_button = button(
            "2. Takibi başlat", self.start_capture, True
        )
        self.stop_button = button("Durdur", self.stop_capture)
        self.stop_button.setEnabled(False)
        layout.addLayout(row(self.start_button, self.stop_button))

        layout.addWidget(button("Tam Sayfa Çalış", self.show_study_mode))

        self.crop_label = label("Altyazı alanı: pencerenin alt %35'i")
        layout.addWidget(self.crop_label)

        self.crop = QSlider(Qt.Orientation.Horizontal)
        self.crop.setRange(0, 90)
        self.crop.setValue(65)
        self.crop.valueChanged.connect(self.crop_changed)
        layout.addWidget(self.crop)
        layout.addWidget(
            label(
                "Önizlemede iki altyazı satırı da görünmeli. "
                "Gerekirse sürgüyü sola çek.",
                "subtitle",
            )
        )

        self.preview = label("Önizleme burada görünecek.")
        self.preview.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.preview.setMinimumHeight(110)
        self.preview.setMaximumHeight(190)
        layout.addWidget(self.preview)

        self.capture_status = label(
            "İlk kullanımda Mac ekran kaydı izni ister. "
            "Okunan altyazı bağlamları yerel olarak saklanır.",
            "status",
        )
        layout.addWidget(self.capture_status)
        layout.addWidget(
            label(
                "Siyah önizleme içerik korumasından kaynaklanabilir. "
                "Bu durumda Altyazı dosyası sekmesini kullan.",
                "subtitle",
            )
        )
        layout.addStretch()
        return page

    def build_practice(self):
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.addWidget(
            label(
                "Önce hatırla, sonra cevabı aç. "
                "Kalıbı kullanarak sesli bir cümle kur.",
                "subtitle",
            )
        )

        card_row = QHBoxLayout()
        card_row.addStretch(1)
        # Populated with the shared Card widget on tab change, see
        # _sync_contextual_panels — this page is the card's primary display
        # while active, unlike the capture pages' side-panel placement.
        self.practice_card_slot = QVBoxLayout()
        card_row.addLayout(self.practice_card_slot, 0)
        card_row.addStretch(1)
        layout.addLayout(card_row)

        layout.addWidget(button("Bir kart getir", self.next_card, True))

        self.auto_button = button("Otomatik tekrar", self.toggle_auto)
        layout.addWidget(self.auto_button)
        layout.addWidget(label("Her kart için süre (saniye)"))

        self.pace = QSpinBox()
        self.pace.setRange(6, 60)
        self.pace.setValue(12)
        self.pace.valueChanged.connect(self.change_pace)
        layout.addWidget(self.pace)

        self.practice_status = label(
            "Otomatik modda cevap, sürenin yarısında açılır. "
            "Biliyorum dediğin kartlar tekrar listesinden çıkar.",
            "status",
        )
        layout.addWidget(self.practice_status)
        layout.addStretch()
        return page

    def build_vocabulary(self):
        page = QWidget()
        outer = QHBoxLayout(page)

        # -- left: search + list + batch actions --------------------------
        left = QVBoxLayout()
        left.addWidget(
            label(
                "Film izlerken bulduğun kalıpları burada yönet.",
                "subtitle",
            )
        )

        self.search = QLineEdit()
        self.search.setPlaceholderText("Kalıp veya Türkçe anlam ara…")
        self.search.textChanged.connect(self.render_table)
        left.addWidget(self.search)

        self.table = QTableWidget(0, 3)
        self.table.setMinimumWidth(300)
        self.table.setHorizontalHeaderLabels(["Kalıp", "Türkçesi", "Durum"])
        header = self.table.horizontalHeader()
        header.setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        header.setSectionResizeMode(2, QHeaderView.ResizeMode.ResizeToContents)
        self.table.setSelectionBehavior(
            QAbstractItemView.SelectionBehavior.SelectRows
        )
        self.table.setSelectionMode(
            QAbstractItemView.SelectionMode.SingleSelection
        )
        self.table.setEditTriggers(
            QAbstractItemView.EditTrigger.NoEditTriggers
        )
        self.table.itemSelectionChanged.connect(self.preview_selected)
        left.addWidget(self.table, 1)

        left.addLayout(
            row(
                button("Biliyorum / geri al", self.toggle_selected),
                button("Sil", self.delete_selected),
            )
        )
        left.addLayout(
            row(
                button("Kartları dışa aktar", self.export_words),
                button("Kartları içe aktar", self.import_words),
            )
        )
        self.word_status = label(
            "Soldan bir kalıp seç (form dolar) veya sağdaki formla yeni kart ekle.",
            "status",
        )
        left.addWidget(self.word_status)

        # -- right: structured add/edit form -------------------------------
        right = QVBoxLayout()
        right.addWidget(label("KART DÜZENLE", "sectionTitle"))

        self.form_term = QLineEdit()
        self.form_term.setPlaceholderText("örn. give it a try")
        right.addLayout(self._form_field("Kalıp (term)", self.form_term))

        category_row = QHBoxLayout()
        self.form_category = QComboBox()
        for text, value in (
            ("Yok", ""),
            ("Fiil (Verb)", "verb"),
            ("İsim (Noun)", "noun"),
            ("Sıfat (Adjective)", "adjective"),
            ("Zarf (Adverb)", "adverb"),
        ):
            self.form_category.addItem(text, value)
        category_row.addLayout(self._form_field("Kategori", self.form_category), 1)

        self.form_is_phrase = QCheckBox("Kalıp / Öbek (Phrase)")
        phrase_column = QVBoxLayout()
        phrase_column.addWidget(label(" ", "subtitle"))
        phrase_column.addWidget(self.form_is_phrase)
        category_row.addLayout(phrase_column, 1)
        right.addLayout(category_row)

        self.form_meaning = QLineEdit()
        right.addLayout(self._form_field("Türkçe anlam", self.form_meaning))

        self.form_explanation = QPlainTextEdit()
        self.form_explanation.setMaximumHeight(70)
        right.addLayout(self._form_field("Açıklama", self.form_explanation))

        self.form_example = QLineEdit()
        right.addLayout(self._form_field("Örnek cümle", self.form_example))

        self.form_translation = QLineEdit()
        right.addLayout(self._form_field("Örneğin Türkçesi", self.form_translation))

        self.form_aliases = QLineEdit()
        self.form_aliases.setPlaceholderText("gave it a try, giving it a try")
        right.addLayout(
            self._form_field(
                "Eşanlamlı / çekim biçimleri (virgülle ayır)", self.form_aliases
            )
        )

        right.addLayout(
            row(
                button("Kaydet", self.save_form_card, True),
                button("Yeni kart", self.new_card_form),
            )
        )

        # Reparented to this slot only while Kelimelerim is the active tab,
        # see _sync_contextual_panels — reuses the same family_label/
        # format_word_family() the capture side panel shows.
        self.vocab_family_container = QWidget()
        self.vocab_family_slot = QVBoxLayout(self.vocab_family_container)
        self.vocab_family_slot.setContentsMargins(0, 6, 0, 0)
        right.addWidget(self.vocab_family_container)

        self.advanced_toggle = button(
            "▸ Gelişmiş: JSON ile toplu ekle / aktar", self.toggle_advanced_json
        )
        self.advanced_toggle.setObjectName("advancedToggle")
        right.addWidget(self.advanced_toggle)

        self.advanced_container = QWidget()
        advanced_layout = QVBoxLayout(self.advanced_container)
        advanced_layout.setContentsMargins(0, 8, 0, 0)
        advanced_layout.addWidget(
            label(
                "JSON yapıştır: tek kart için {...}, çoklu kart için "
                "[{...}, {...}]. 1–5000 kart ekleyebilirsin; aynı term "
                "güncellenir, gönderilmeyen alanlar korunur.",
                "subtitle",
            )
        )
        self.bulk = QPlainTextEdit()
        self.bulk.setPlaceholderText(
            '[\n  {\n    "term": "give it a try",\n'
            '    "meaning": "bir denemek / şans vermek",\n'
            '    "explanation": "Sonuçtan emin olmasan da denemeyi önerir.",\n'
            '    "example": "I\'m not sure, but I\'ll give it a try.",\n'
            '    "translation": "Emin değilim ama bir deneyeceğim.",\n'
            '    "aliases": [\n      "gave it a try",\n      "giving it a try"\n    ]\n  }\n]'
        )
        self.bulk.setMinimumHeight(140)
        self.bulk.setMaximumHeight(240)
        advanced_layout.addWidget(self.bulk)
        advanced_layout.addWidget(button("JSON kartlarını kaydet", self.add_words))
        self.advanced_container.setVisible(False)
        right.addWidget(self.advanced_container)

        right.addStretch(1)

        outer.addLayout(left, 3)
        outer.addLayout(right, 4)
        return page

    @staticmethod
    def _form_field(caption, widget):
        column = QVBoxLayout()
        column.addWidget(label(caption, "subtitle"))
        column.addWidget(widget)
        return column

    def toggle_advanced_json(self):
        visible = not self.advanced_container.isVisible()
        self.advanced_container.setVisible(visible)
        self.advanced_toggle.setText(
            ("▾" if visible else "▸") + " Gelişmiş: JSON ile toplu ekle / aktar"
        )

    def build_subtitles(self):
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.addWidget(
            label(
                "Filme uygun İngilizce SRT/VTT dosyasını seç. "
                "İnternet veya ekran izni gerekmez.",
                "subtitle",
            )
        )
        layout.addWidget(
            button("Altyazı dosyası seç", self.load_subtitles, True)
        )
        self.srt_status = label("Bir SRT/VTT dosyası seç.", "status")
        layout.addWidget(self.srt_status)
        layout.addWidget(label("Apple TV'de görünen süre"))

        self.time_input = QLineEdit("00:00:00")
        layout.addLayout(
            row(self.time_input, button("Süreyi eşle", self.sync_subtitles))
        )

        self.srt_button = button("Başlat", self.toggle_srt, True)
        self.srt_button.setEnabled(False)
        layout.addWidget(self.srt_button)

        layout.addWidget(button("Tam Sayfa Çalış", self.show_study_mode))

        self.clock = label("00:00:00", "title")
        self.clock.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addLayout(
            row(
                button("−5 sn", lambda: self.seek(self.position() - 5)),
                self.clock,
                button("+5 sn", lambda: self.seek(self.position() + 5)),
            )
        )
        layout.addWidget(
            label(
                "Bu mod Apple TV'yi kontrol etmez. Filmde duraklatma "
                "veya ileri sarma yapınca buradaki saati de eşle.",
                "subtitle",
            )
        )
        layout.addStretch()
        return page

    def show_floating(self):
        self.render_card()
        self.render_subtitle()
        self.refresh_queue_preview()
        self.floating.show()
        self.floating.raise_()

    def render_card(self):
        for card in (self.card, self.floating.card):
            card.update_word(self.current, self.revealed, self.quote)

        hint = (
            format_word_family(self.current.word_family)
            if self.current and self.revealed else ""
        )
        self.family_label.setVisible(bool(hint))
        self.family_label.setText(hint)

    def render_subtitle(self):
        has_text = bool(self.live_text.strip())
        content = (
            highlighted_subtitle(self.live_text, self.words)
            if has_text
            else "İngilizce altyazı burada görünecek."
        )
        self.large_subtitle.setText(content)
        self.floating.subtitle.setText(content)

        previous_text, next_text = self._subtitle_neighbors()
        self.study_window.set_subtitle_context(
            previous_text,
            content if has_text else "",
            next_text,
            self._subtitle_status_text(),
        )

    def _subtitle_neighbors(self):
        if self.source == "srt" and self.cues:
            position = self.position()
            index = next(
                (i for i, cue in enumerate(self.cues) if cue.start <= position < cue.end),
                None,
            )
            if index is None:
                return None, None
            previous = self.cues[index - 1].text if index > 0 else None
            following = self.cues[index + 1].text if index + 1 < len(self.cues) else None
            return previous, following
        if self.source == "capture":
            return (self._previous_live_text or None), None
        return None, None

    def _subtitle_status_text(self):
        if self.source == "capture":
            return "Canlı izleme açık"
        if self.source == "srt":
            state = "oynatılıyor" if self.srt_playing else "duraklatıldı"
            return f"Altyazı dosyası {state} · {format_time(self.position())}"
        return "İzleme kapalı"

    def refresh_queue_preview(self):
        active = {w.id: w for w in self.words if not w.known}
        upcoming = []
        count = 0

        for queued_word, *_rest in self.matcher.pending:
            word = active.get(queued_word.id)
            if word is None:
                continue
            count += 1
            if len(upcoming) < 3:
                upcoming.append(word)

        state = (
            count,
            tuple((w.id, w.term, w.meaning, w.explanation) for w in upcoming),
        )
        if state == self._preview_state:
            return
        self._preview_state = state

        self.floating.queue_title.setText(
            f"Sıradaki {len(upcoming)} kart · Kuyrukta {count}"
        )
        self.floating.queue_empty.setVisible(not upcoming)

        for index, preview in enumerate(self.floating.previews):
            if index < len(upcoming):
                preview.show_word(index + 1, upcoming[index])
            else:
                preview.hide()

    def display(self, word, quote="", revealed=True):
        self.current = word
        self.quote = quote
        self.revealed = revealed
        try:
            self.store.mark_seen(word.id)
        except Exception as error:
            self.warning(str(error))
        self.render_card()
        self.refresh_summary()

    def refresh_summary(self):
        active = sum(not word.known for word in self.words)
        self.summary.setText(
            f"{active} aktif kalıp · Bugün "
            f"{self.store.today_count()} farklı kalıpla karşılaştın"
        )

    def refresh_words(self):
        self.words = self.store.words()
        if self.current:
            self.current = next(
                (w for w in self.words if w.id == self.current.id), None
            )

        self.matcher.reconcile(self.words)
        self._srt_processed.clear()
        self.render_table()
        self.refresh_summary()
        self.render_card()
        self.render_subtitle()
        self.refresh_queue_preview()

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
            self.tip.setText(
                "Bu kart aktif kaldı; yeni bir kullanımında "
                "kuyruk kuralına göre tekrar gösterilecek."
            )

    def stop_auto(self):
        self.auto.stop()
        self.answer_timer.stop()
        self.auto_button.setText("Otomatik tekrar")

    def next_card(self):
        self.stop_capture()
        self.pause_srt()
        self._srt_finished = False

        if self.source != "practice":
            self.matcher.reset()
        self.source = "practice"
        self.answer_timer.stop()

        word = self.deck.next(self.words)
        if word is None:
            self.stop_auto()
            self.current = None
            self.render_card()
            self.practice_status.setText(
                "Aktif kart kalmadı. Kelimelerim'den kartları geri alabilirsin."
            )
            return

        self.display(word, revealed=False)
        if self.auto.isActive():
            self.answer_timer.start(self.pace.value() * 500)
        self.refresh_queue_preview()

    def toggle_auto(self):
        if self.auto.isActive():
            self.stop_auto()
        else:
            self.auto.start(self.pace.value() * 1000)
            self.auto_button.setText("Tekrarı durdur")
            self.next_card()

    def change_pace(self):
        if hasattr(self, "auto") and self.auto.isActive():
            self.auto.start(self.pace.value() * 1000)
            self.next_card()

    def tab_changed(self, index):
        if not hasattr(self, "auto"):
            return
        self.stop_auto()
        self.stop_capture()
        self.pause_srt()
        self.source = "idle"
        self.matcher.reset()
        self._srt_scan_at = None
        self._srt_finished = False
        self.live_text = ""
        self.render_subtitle()
        self.refresh_queue_preview()
        self._sync_contextual_panels(index)

    def selected_word(self):
        item = self.table.item(self.table.currentRow(), 0)
        if item is None:
            return None
        word_id = item.data(Qt.ItemDataRole.UserRole)
        return next((w for w in self.words if w.id == word_id), None)

    def render_table(self):
        self.table.blockSignals(True)
        try:
            needle = normalize(self.search.text())
            words = [
                w for w in self.words
                if needle in normalize(w.term + " " + w.meaning)
            ]
            self.table.setRowCount(len(words))
            for index, word in enumerate(words):
                values = (
                    word.term,
                    word.meaning,
                    "Biliniyor" if word.known else "Tekrar",
                )
                for column, text in enumerate(values):
                    item = QTableWidgetItem(text)
                    item.setData(Qt.ItemDataRole.UserRole, word.id)
                    if column == 0:
                        hint = format_word_family(word.word_family)
                        if hint:
                            item.setToolTip(hint)
                    self.table.setItem(index, column, item)
        finally:
            self.table.blockSignals(False)

    def preview_selected(self):
        word = self.selected_word()
        if word:
            self.current, self.quote, self.revealed = word, "", True
            self.render_card()
            self._load_word_into_form(word)

    def _load_word_into_form(self, word):
        self.form_term.setText(word.term)
        self.form_meaning.setText(word.meaning)
        self.form_explanation.setPlainText(word.explanation)
        self.form_example.setText(word.example)
        self.form_translation.setText(word.translation)
        index = self.form_category.findData(word.category)
        self.form_category.setCurrentIndex(max(0, index))
        self.form_is_phrase.setChecked(word.is_phrase)
        self.form_aliases.setText(", ".join(word.aliases))

    def new_card_form(self):
        self.table.clearSelection()
        self.form_term.clear()
        self.form_meaning.clear()
        self.form_explanation.clear()
        self.form_example.clear()
        self.form_translation.clear()
        self.form_category.setCurrentIndex(0)
        self.form_is_phrase.setChecked(False)
        self.form_aliases.clear()
        self.form_term.setFocus()

    def save_form_card(self):
        term = self.form_term.text().strip()
        if not normalize(term):
            self.warning("Kalıp (term) alanı zorunlu.")
            return

        existing = next(
            (w for w in self.store.words() if normalize(w.term) == normalize(term)),
            None,
        )
        data = (
            {field: getattr(existing, field) for field in ("known", "word_family", "related_usages")}
            if existing else {}
        )
        data.update({
            "term": term,
            "meaning": self.form_meaning.text().strip(),
            "explanation": self.form_explanation.toPlainText().strip(),
            "example": self.form_example.text().strip(),
            "translation": self.form_translation.text().strip(),
            "category": self.form_category.currentData() or "",
            "is_phrase": self.form_is_phrase.isChecked(),
            "aliases": [a.strip() for a in self.form_aliases.text().split(",") if a.strip()],
        })

        try:
            word = Word.from_dict(data)
            self.store.upsert([word], merge=False)
            self.refresh_words()
            self.word_status.setText(f"“{term}” kaydedildi.")
            self.new_card_form()
        except ValueError as error:
            self.warning(str(error))

    def add_words(self):
        import json

        try:
            raw = self.bulk.toPlainText().strip()

            if not raw:
                raise ValueError("Önce JSON biçiminde kart ekle.")

            if len(raw.encode("utf-8")) > 10_000_000:
                raise ValueError("JSON metni 10 MB'den küçük olmalı.")

            # Sohbetten kopyalanan ```json bloklarını da kabul et.
            lines = raw.splitlines()
            if (
                len(lines) >= 3
                and lines[0].strip().lower() in ("```", "```json")
                and lines[-1].strip() == "```"
            ):
                raw = "\n".join(lines[1:-1])

            try:
                payload = json.loads(raw)
            except json.JSONDecodeError as error:
                raise ValueError(
                    f"JSON hatası: {error.lineno}. satır, "
                    f"{error.colno}. sütun.\n"
                    f"{error.msg}\n\n"
                    "Çift tırnakları ve virgülleri kontrol et."
                ) from error

            # Tek kart, kart listesi veya mevcut dışa aktarma biçimi.
            if isinstance(payload, dict) and "words" in payload:
                items = payload["words"]
            elif isinstance(payload, dict):
                items = [payload]
            else:
                items = payload

            if not isinstance(items, list):
                raise ValueError(
                    "Tek kart için JSON nesnesi, çoklu kart için JSON listesi kullan."
                )

            if not 1 <= len(items) <= 5000:
                raise ValueError("Bir seferde 1–5000 kart ekleyebilirsin.")

            existing = {
                normalize(word.term): word
                for word in self.store.words()
            }

            fields = (
                "term", "meaning", "explanation",
                "example", "translation", "aliases", "known",
                "category", "is_phrase", "word_family", "related_usages",
            )
            allowed = set(fields) | {"id"}
            seen = set()
            prepared = []
            added = 0
            updated = 0

            # Önce bütün kartları doğrula; sonra tek işlemde kaydet.
            for index, item in enumerate(items, start=1):
                if not isinstance(item, dict):
                    raise ValueError(f"{index}. kart bir JSON nesnesi olmalı.")

                unknown = set(item) - allowed
                if unknown:
                    raise ValueError(
                        f"{index}. kartta tanınmayan alanlar: "
                        + ", ".join(sorted(unknown))
                    )

                term = item.get("term")
                if not isinstance(term, str) or not normalize(term):
                    raise ValueError(
                        f"{index}. kartta geçerli bir term alanı gerekli."
                    )

                key = normalize(term)
                if key in seen:
                    raise ValueError(
                        f"Aynı listede '{term}' birden fazla kez yazılmış."
                    )
                seen.add(key)

                if "known" in item and not isinstance(item["known"], bool):
                    raise ValueError(
                        f"{term}: known alanı true veya false olmalı."
                    )

                if "is_phrase" in item and not isinstance(item["is_phrase"], bool):
                    raise ValueError(
                        f"{term}: is_phrase alanı true veya false olmalı."
                    )

                old = existing.get(key)
                if old is not None:
                    data = {
                        field: getattr(old, field)
                        for field in fields
                    }
                    updated += 1
                else:
                    data = {}
                    added += 1

                # Gönderilmeyen alanlar mevcut kartta korunur.
                # Açıkça gönderilen "" veya [] ise alanı temizler.
                for field in fields:
                    if field in item:
                        data[field] = item[field]

                # JSON'daki id yerel veritabanı kimliğini değiştirmez.
                try:
                    prepared.append(Word.from_dict(data))
                except ValueError as error:
                    raise ValueError(f"{index}. kart: {error}") from error

            self.store.upsert(prepared, merge=False)
            self.bulk.clear()
            self.refresh_words()
            self.word_status.setText(
                f"{added} yeni kart eklendi, {updated} kart güncellendi."
            )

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
        if word is None:
            return

        answer = QMessageBox.question(
            self,
            "Kartı sil",
            f"“{word.term}” ve bu karta bağlı film kullanımları silinsin mi?",
        )
        if answer != QMessageBox.StandardButton.Yes:
            return

        try:
            self.store.delete(word.id)
            self.refresh_words()
        except Exception as error:
            self.warning(str(error))

    def export_words(self):
        path, _ = QFileDialog.getSaveFileName(
            self, "Kartları dışa aktar", "kaliplarim.json", "JSON (*.json)"
        )
        if path:
            try:
                self.store.export_json(Path(path))
                self.word_status.setText(
                    "Kartlar kaydedildi. Film bağlamları bu JSON'a dahil değil."
                )
            except Exception as error:
                self.warning(str(error))

    def import_words(self):
        path, _ = QFileDialog.getOpenFileName(
            self, "Kartları içe aktar", "", "JSON (*.json)"
        )
        if path:
            try:
                count = self.store.import_json(Path(path))
                self.refresh_words()
                self.word_status.setText(f"{count} kart içe aktarıldı.")
            except Exception as error:
                self.warning(str(error))

    def warning(self, message):
        QMessageBox.warning(self, "Kalıp Pusulası", message)

    def list_windows(self):
        if self.busy:
            self.capture_status.setText(
                "Önceki ekran isteği tamamlanıyor; biraz sonra yeniden dene."
            )
            return

        self.stop_capture()
        try:
            from .mac_capture import request_screen_permission

            if not request_screen_permission():
                self.capture_status.setText(
                    "Sistem Ayarları → Gizlilik ve Güvenlik → "
                    "Ekran Kaydı bölümünde PyCharm/Python'a izin ver."
                )
                return
        except Exception as error:
            self.capture_status.setText(str(error))
            return

        self.busy = True
        self.refresh_button.setEnabled(False)
        self.capture_status.setText("Açık pencereler aranıyor…")
        self.work_requested.emit(self.token, "windows", None)

    def window_changed(self):
        if hasattr(self, "start_button"):
            self.stop_capture()

    def crop_changed(self, value):
        self.crop_label.setText(
            f"Altyazı alanı: pencerenin alt %{100 - value}'i"
        )
        self.last_readable = time.monotonic()
        self.token += 1
        self.matcher.reset()
        self.matcher.end_live_source()
        self.live_text = ""
        self.render_subtitle()
        self.refresh_queue_preview()

    def start_capture(self):
        if self.windows.currentData() is None:
            self.capture_status.setText(
                "Önce pencereleri bul ve Apple TV penceresini seç."
            )
            return
        if self.source == "capture":
            return

        try:
            self.matcher.start_live_source(
                self.windows.currentText() or "Canlı film oturumu"
            )
        except Exception as error:
            self.warning(f"Altyazı kaydı başlatılamadı: {error}")
            return

        self.stop_auto()
        self.pause_srt()
        self._srt_finished = False
        self.token += 1
        self.source = "capture"
        self.matcher.reset()
        self.study_window.controller.reset()
        self.last_readable = time.monotonic()
        self.last_capture = 0.0
        self.live_text = ""
        self._previous_live_text = ""
        self.start_button.setEnabled(False)
        self.stop_button.setEnabled(True)
        self.capture_status.setText("Takip açık. İlk altyazı bekleniyor…")
        self.render_subtitle()
        self.refresh_queue_preview()

    def stop_capture(self):
        if self.source == "capture":
            self.token += 1
            self.source = "idle"
            self.matcher.reset()
            self.matcher.end_live_source()
            self.live_text = ""
            self._previous_live_text = ""
            self.quote = ""
            self.capture_status.setText("Ekran takibi durduruldu.")
            self.preview.clear()
            self.preview.setText("Takip durduruldu.")
            self.render_card()
            self.render_subtitle()
            self.refresh_queue_preview()

        self.start_button.setEnabled(True)
        self.stop_button.setEnabled(False)

    def tracking_error(self, error):
        self.stop_capture()
        self.pause_srt()
        self.source = "idle"
        self._srt_finished = False
        message = f"Altyazı kaydı durduruldu: {error}"
        self.capture_status.setText(message)
        self.srt_status.setText(message)
        self.refresh_queue_preview()

    @Slot(int, str, object, str)
    def work_completed(self, token, operation, result, error):
        self.busy = False
        self.refresh_button.setEnabled(True)

        if self.closing or token != self.token:
            return

        if error:
            self.tracking_error(error)
            return

        if operation == "windows":
            self.windows.blockSignals(True)
            try:
                self.windows.clear()
                for window in result:
                    self.windows.addItem(window["label"], window["id"])
            finally:
                self.windows.blockSignals(False)
            self.capture_status.setText(
                "Apple TV penceresini seçip Takibi başlat'a bas."
                if result else "Pencere bulunamadı."
            )
            return

        if operation != "capture" or self.source != "capture":
            return

        try:
            text, png_bytes = result
            pixmap = QPixmap()
            pixmap.loadFromData(png_bytes, "PNG")
            self.preview.setPixmap(
                pixmap.scaled(
                    max(100, self.preview.width()),
                    180,
                    Qt.AspectRatioMode.KeepAspectRatio,
                    Qt.TransformationMode.SmoothTransformation,
                )
            )

            now = time.monotonic()
            if text.strip():
                self.last_readable = now
                self.capture_status.setText(
                    "Takip açık · Kullanımlar kaydediliyor."
                )

            self.matcher.feed(text, self.words, now)
            if self.live_text.strip() and text_key(text) != text_key(self.live_text):
                self._previous_live_text = self.live_text
            self.live_text = text
            self.render_subtitle()
            self.refresh_queue_preview()

        except Exception as exception:
            self.tracking_error(exception)

    def position(self):
        elapsed = (
            time.monotonic() - self.srt_started
            if self.srt_playing else 0
        )
        return self.srt_position + elapsed

    def pause_srt(self):
        self.srt_position = self.position()
        self.srt_playing = False
        self.srt_button.setText("Başlat")

    def seek(self, value):
        self.srt_position = max(0, value)
        self.srt_started = time.monotonic()
        self.matcher.reset()
        self._srt_scan_at = None
        self._srt_finished = False
        position = self.position()
        self.clock.setText(format_time(position))
        self.live_text = " ".join(
            cue.text for cue in self.cues
            if cue.start <= position < cue.end
        )
        self.render_subtitle()
        self.refresh_queue_preview()

    def load_subtitles(self):
        path, _ = QFileDialog.getOpenFileName(
            self, "İngilizce altyazı seç", "", "Altyazı (*.srt *.vtt)"
        )
        if path:
            self.open_subtitle_path(Path(path))

    def open_subtitle_path(self, path):
        try:
            if path.stat().st_size > 15_000_000:
                raise ValueError(
                    "Altyazı dosyası 15 MB'den küçük olmalı."
                )
            try:
                content = path.read_text(encoding="utf-8-sig")
            except UnicodeDecodeError:
                content = path.read_text(encoding="cp1252")

            cues = parse_subtitles(content)
            if not cues:
                raise ValueError("Geçerli altyazı satırı bulunamadı.")

            source_id = self.matcher.register_subtitles(
                name=path.name,
                cues=cues,
                source_key=str(path.resolve()),
            )

            self.stop_capture()
            self.stop_auto()
            self.pause_srt()
            self.study_window.controller.reset()
            self.cues = cues
            self.subtitle_source_id = source_id
            self._srt_processed.clear()
            self.seek(0)
            self.srt_button.setEnabled(True)
            self.srt_status.setText(
                f"{path.name} · {len(cues)} satır. "
                "Filmdeki süreyi eşle ve birlikte başlat."
            )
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
        if not self.cues or self.subtitle_source_id is None:
            return

        self.stop_capture()
        self.stop_auto()
        self.source = "srt"
        self._srt_finished = False
        self.srt_started = time.monotonic()
        self.srt_playing = True
        self.srt_button.setText("Duraklat")

    def process_srt(self, now):
        position = self.position()
        previous_position = self._srt_scan_at
        self.clock.setText(format_time(position))

        for index, cue in enumerate(self.cues):
            if index in self._srt_processed:
                continue

            if previous_position is None:
                encountered = cue.start <= position < cue.end
            else:
                encountered = (
                    cue.start <= position
                    and cue.end > previous_position
                )

            if encountered:
                self.matcher.process_subtitle(
                    self.subtitle_source_id, index, self.words, now
                )
                self._srt_processed.add(index)

        self._srt_scan_at = position
        text = " ".join(
            cue.text for cue in self.cues
            if cue.start <= position < cue.end
        )
        if text != self.live_text:
            self.live_text = text
            self.render_subtitle()

        if self.cues and position > max(cue.end for cue in self.cues) + 1:
            self.pause_srt()
            self._srt_finished = True
            self.srt_status.setText(
                "Altyazı bitti. Bekleyen kartlar sırayla gösteriliyor."
            )

    def tick(self):
        if self.closing:
            return

        now = time.monotonic()

        if self.source == "capture":
            if not self.busy and now - self.last_capture >= 1.5:
                self.busy = True
                self.last_capture = now
                self.work_requested.emit(
                    self.token,
                    "capture",
                    (
                        self.windows.currentData(),
                        self.crop.value() / 100,
                    ),
                )

            if now - self.last_readable > 18:
                self.capture_status.setText(
                    "18 saniyedir yazı okunamadı. "
                    "Altyazıyı ve alan ayarını kontrol et."
                )

        try:
            if self.source == "srt" and self.srt_playing:
                self.process_srt(now)

            can_show = (
                self.source == "capture"
                or (
                    self.source == "srt"
                    and (self.srt_playing or self._srt_finished)
                )
            )
            if can_show:
                match = self.matcher.pop(
                    now,
                    {word.id for word in self.words if not word.known},
                )
                if match:
                    word, quote, match_start, match_end = match
                    self.display(word, quote)
                    request = self._build_context_request(word, quote, match_start, match_end)
                    self._last_context_request = request
                    self.study_window.note_background_hit(word, request)

        except Exception as error:
            self.tracking_error(error)

        self.refresh_queue_preview()

    def _build_context_request(self, word, quote, match_start=-1, match_end=-1):
        """Freeze the previous/current/next subtitle (and the exact matched
        span already known by the matcher) at this exact moment — reused by
        AI context analysis later, even if the live subtitle has since moved
        on. `match_start`/`match_end` come straight from OccurrenceTracker's
        queue (ultimately core.find_matches's Match), never recomputed here."""
        previous_text, next_text = self._subtitle_neighbors()
        return ContextAnalysisRequest(
            target=word.term,
            previous_subtitle=previous_text or "",
            current_subtitle=quote,
            next_subtitle=next_text or "",
            match_start=match_start,
            match_end=match_end,
        )

    def show_study_mode(self):
        self.study_window.ensure_started(self.current, self._last_context_request)
        self.study_window.show()
        self.study_window.raise_()
        self.study_window.activateWindow()

    def study_mode_next(self):
        active_ids = {word.id for word in self.words if not word.known}
        match = self.matcher.pop_immediate(time.monotonic(), active_ids)
        if match is None:
            self.study_window.status_label.setText(
                "Kuyrukta başka eşleşme yok. Altyazı akışını izlemeye devam et."
            )
            return
        word, quote, match_start, match_end = match
        self.display(word, quote)
        request = self._build_context_request(word, quote, match_start, match_end)
        self._last_context_request = request
        self.study_window.show_hit(word, request)

    def study_mode_known(self):
        current = self.study_window.controller.current()
        if current is None:
            return
        word, _ = current
        try:
            self.store.set_known(word.id, True)
            self.refresh_words()
        except Exception as error:
            self.warning(str(error))
            return
        self.study_window.advance()

    def on_ai_provider_changed(self, provider_key):
        self.store.set_setting("ai_provider", provider_key)
        self.study_window.refresh_provider_status(self.ai_service.all_statuses(), provider_key)

    def on_ai_analyze_requested(self):
        if self._ai_in_flight:
            return

        current = self.study_window.controller.current()
        if current is None:
            return
        _, request = current
        provider_key = self.study_window.selected_provider()
        if provider_key is None:
            return

        try:
            status = self.ai_service.status_for(provider_key)
        except ValueError as error:
            self.study_window.show_ai_error(str(error), request)
            return

        if not status.configured:
            self.study_window.show_ai_error(
                f"{status.label} için API anahtarı yapılandırılmamış.", request
            )
            return

        cache_key = compute_cache_key(request, provider_key, status.model, CONTEXT_PROMPT_VERSION)
        cached = self.store.get_context_ai_analysis(cache_key)
        if cached is not None:
            self.study_window.render_ai_result(result_from_cache(cached), request)
            return

        self._ai_in_flight = True
        self._ai_pending = (cache_key, request, provider_key, status.model)
        self.study_window.set_ai_loading(True)

        thread = QThread(self)
        worker = AIAnalysisWorker(self.ai_service, provider_key, request)
        worker.moveToThread(thread)
        thread.started.connect(worker.run)
        # Connecting to a bound method of `self` (a QObject living on the
        # main thread) — not a plain lambda — is required for Qt to queue
        # delivery onto the main thread's event loop; a lambda has no thread
        # affinity of its own and would otherwise run on the worker thread,
        # where touching self.store's sqlite3 connection is unsafe.
        worker.finished.connect(self._on_ai_worker_finished, Qt.ConnectionType.QueuedConnection)
        worker.finished.connect(thread.quit)
        thread.finished.connect(worker.deleteLater)
        thread.finished.connect(thread.deleteLater)
        # Keep references alive for the duration of the request.
        self._ai_thread = thread
        self._ai_worker = worker
        thread.start()

    def _on_ai_worker_finished(self, result, error):
        cache_key, request, provider_key, model = self._ai_pending
        self._ai_pending = None
        self._ai_analysis_finished(cache_key, request, provider_key, model, result, error)

    def _ai_analysis_finished(self, cache_key, request, provider_key, model, result, error):
        self._ai_in_flight = False
        self._ai_thread = None
        self._ai_worker = None
        self.study_window.set_ai_loading(False)

        if error:
            self.study_window.show_ai_error(error, request)
            return

        self.store.save_context_ai_analysis(
            cache_key,
            request.target, request.previous_subtitle, request.current_subtitle, request.next_subtitle,
            provider_key, model, CONTEXT_PROMPT_VERSION,
            {
                "contextual_meaning": result.contextual_meaning,
                "grammar_role": result.grammar_role,
                "pattern_or_type": result.pattern_or_type,
                "explanation_tr": result.explanation_tr,
                "confusion_note": result.confusion_note,
                "examples": [
                    {"english": example.english, "turkish": example.turkish}
                    for example in result.examples
                ],
            },
        )
        self.study_window.render_ai_result(result, request)

    def closeEvent(self, event):
        context_window = getattr(self, "_contexts_window", None)
        if context_window is not None:
            context_window.close()
        if self.thread.isRunning():
            self.closing = True
            self.token += 1
            self.timer.stop()
            self.stop_auto()
            self.pause_srt()
            self.stop_capture()
            self.floating.hide()
            self.study_window.hide()
            self.setEnabled(False)
            self.capture_status.setText(
                "Ekran isteği tamamlanıyor; uygulama kapanacak…"
            )
            self.thread.requestInterruption()
            self.thread.quit()
            event.ignore()
            return

        if not self.closed_store:
            # OccurrenceTracker aynı Store bağlantısını kullanır.
            self.store.close()
            self.closed_store = True

        self.floating.close()
        self.study_window.close()
        event.accept()

    @Slot()
    def finish_close(self):
        if self.closing:
            self.close()


    def show_contexts(self, _checked=False):
        if getattr(self, "_contexts_window", None) is None:
            self._contexts_window = ContextWindow(self.store, self, analyzer=self.ai_analyzer)

        card_id = self.current.id if self.current else None
        self._contexts_window.reload(card_id)
        self._contexts_window.show()
        self._contexts_window.raise_()
        self._contexts_window.activateWindow()


def run():
    # Local file read only, never a network call — populates os.environ from
    # .env if present (e.g. AI provider keys). A no-op if .env doesn't exist,
    # so the app still starts and runs fully offline without it.
    load_dotenv()

    application = QApplication(sys.argv)
    application.setApplicationName("Kalıp Pusulası")
    application.setOrganizationName("KalipPusulasi")
    application.setStyle("Fusion")
    application.setFont(QFont("Arial", 12))
    application.setStyleSheet(STYLE)

    store = None
    try:
        store = Store()
        window = MainWindow(store)
    except Exception as error:
        if store is not None:
            store.close()
        QMessageBox.critical(
            None, "Uygulama başlatılamadı", str(error)
        )
        return 1

    window.show()
    return application.exec()
# CONTEXT_WINDOW_MIGRATION_V1

# JSON_CARD_EDITOR_V1
