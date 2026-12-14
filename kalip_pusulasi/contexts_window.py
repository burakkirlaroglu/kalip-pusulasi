"""Kartların filmdeki gerçek kullanım bağlamlarını gösterir."""
from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QAbstractItemView,
    QComboBox,
    QDialog,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMessageBox,
    QPushButton,
    QSplitter,
    QTableWidget,
    QTableWidgetItem,
    QTextBrowser,
    QVBoxLayout,
    QWidget,
)

from .ai_analysis import NullAiAnalyzer

_AI_PLACEHOLDER = (
    "Bu kullanım için AI açıklaması iste: \"AI ile açıkla\" düğmesine bas."
)


class ContextWindow(QDialog):
    PAGE_SIZE = 50

    def __init__(self, store, parent=None, analyzer=None):
        super().__init__(parent)
        self.store = store
        self.analyzer = analyzer if analyzer is not None else NullAiAnalyzer()
        self.words = []
        self.offset = 0
        self.total = 0
        self.rows = []

        self.setWindowTitle("Kalıp Pusulası · Film bağlamları")
        self.resize(1100, 780)
        self.setModal(False)

        outer = QVBoxLayout(self)
        outer.setSpacing(12)

        description = QLabel(
            "Bir kalıp seç; kaydedilen gerçek kullanımını "
            "önceki ve sonraki altyazıyla birlikte oku."
        )
        description.setWordWrap(True)
        outer.addWidget(description)

        controls = QHBoxLayout()
        self.source = QComboBox()
        self.source.setMinimumWidth(280)
        self.source.currentIndexChanged.connect(self.restart_page)

        refresh = QPushButton("Yenile")
        refresh.clicked.connect(lambda: self.reload())
        controls.addWidget(QLabel("Film / oturum:"))
        controls.addWidget(self.source, 1)
        controls.addWidget(refresh)
        outer.addLayout(controls)

        split = QSplitter(Qt.Orientation.Horizontal)

        left = QWidget()
        left_layout = QVBoxLayout(left)
        left_layout.setContentsMargins(0, 0, 0, 0)

        self.search = QLineEdit()
        self.search.setPlaceholderText("Kalıp veya Türkçe anlam ara…")
        self.search.textChanged.connect(self.filter_words)
        left_layout.addWidget(self.search)

        self.cards = QListWidget()
        self.cards.currentItemChanged.connect(self.restart_page)
        left_layout.addWidget(self.cards, 1)
        split.addWidget(left)

        right = QWidget()
        right_layout = QVBoxLayout(right)
        right_layout.setContentsMargins(0, 0, 0, 0)

        self.summary = QLabel("Bir kalıp seç.")
        self.summary.setWordWrap(True)
        right_layout.addWidget(self.summary)

        self.table = QTableWidget(0, 4)
        self.table.setHorizontalHeaderLabels(
            ["Film / oturum", "Satır", "Eşleşme", "Altyazı"]
        )
        self.table.setSelectionBehavior(
            QAbstractItemView.SelectionBehavior.SelectRows
        )
        self.table.setSelectionMode(
            QAbstractItemView.SelectionMode.SingleSelection
        )
        self.table.setEditTriggers(
            QAbstractItemView.EditTrigger.NoEditTriggers
        )

        header = self.table.horizontalHeader()
        for column in (0, 1, 2):
            header.setSectionResizeMode(
                column, QHeaderView.ResizeMode.ResizeToContents
            )
        header.setSectionResizeMode(
            3, QHeaderView.ResizeMode.Stretch
        )
        self.table.currentCellChanged.connect(self.show_context)
        right_layout.addWidget(self.table, 1)

        paging = QHBoxLayout()
        self.previous_button = QPushButton("← Önceki")
        self.next_button = QPushButton("Sonraki →")
        self.page_label = QLabel()

        self.previous_button.clicked.connect(self.previous_page)
        self.next_button.clicked.connect(self.next_page)

        paging.addWidget(self.previous_button)
        paging.addWidget(self.page_label, 1)
        paging.addWidget(self.next_button)
        right_layout.addLayout(paging)

        self.context = QTextBrowser()
        self.context.setMinimumHeight(250)
        right_layout.addWidget(self.context, 1)

        ai_controls = QHBoxLayout()
        self.ai_button = QPushButton("AI ile açıkla")
        self.ai_button.setEnabled(False)
        self.ai_button.clicked.connect(self.request_ai_analysis)
        ai_controls.addWidget(self.ai_button)
        ai_controls.addStretch(1)
        right_layout.addLayout(ai_controls)

        self.ai_panel = QTextBrowser()
        self.ai_panel.setMinimumHeight(150)
        self.ai_panel.setPlainText(_AI_PLACEHOLDER)
        right_layout.addWidget(self.ai_panel, 1)

        split.addWidget(right)
        split.setStretchFactor(0, 1)
        split.setStretchFactor(1, 3)
        split.setSizes([260, 820])
        outer.addWidget(split, 1)

        hint = QLabel(
            "Aynı cümlede iki ayrı eşleşme, iki kullanım sayılır. "
            "Bu pencere gösterim kuyruğunu değiştirmez. "
            "İzleme sürerken yeni kayıtları almak için Yenile'ye bas."
        )
        hint.setWordWrap(True)
        outer.addWidget(hint)

    def selected_card_id(self):
        item = self.cards.currentItem()
        return (
            item.data(Qt.ItemDataRole.UserRole)
            if item is not None else None
        )

    def reload(self, preferred_card_id=None):
        selected = (
            preferred_card_id
            if preferred_card_id is not None
            else self.selected_card_id()
        )
        selected_source = self.source.currentData()

        try:
            self.words = self.store.words()
            sources = self.store.list_occurrence_sources()
        except Exception as error:
            QMessageBox.warning(self, "Bağlamlar", str(error))
            return

        self.source.blockSignals(True)
        self.source.clear()
        self.source.addItem("Bütün filmler / oturumlar", None)

        for source in sources:
            text = (
                f"{source['name']} · {source['created_at']} "
                f"· #{source['id']}"
            )
            self.source.addItem(text, source["id"])

        index = self.source.findData(selected_source)
        self.source.setCurrentIndex(max(0, index))
        self.source.blockSignals(False)

        self.populate_cards(selected)

    def filter_words(self, _text=""):
        self.populate_cards(self.selected_card_id())

    def populate_cards(self, preferred_card_id=None):
        needle = self.search.text().strip().casefold()

        self.cards.blockSignals(True)
        self.cards.clear()
        selected_item = None

        for word in self.words:
            haystack = (
                word.term + " " + word.meaning
            ).casefold()
            if needle and needle not in haystack:
                continue

            item = QListWidgetItem(
                word.term + (" ✓" if word.known else "")
            )
            item.setData(Qt.ItemDataRole.UserRole, word.id)
            item.setToolTip(word.meaning)
            self.cards.addItem(item)

            if word.id == preferred_card_id:
                selected_item = item

        if selected_item is not None:
            self.cards.setCurrentItem(selected_item)
        elif self.cards.count():
            self.cards.setCurrentRow(0)

        self.cards.blockSignals(False)
        self.restart_page()

    def restart_page(self, *_args):
        self.offset = 0
        self.load_page()

    def load_page(self):
        card_id = self.selected_card_id()
        self.rows = []
        self.total = 0

        if card_id is not None:
            try:
                self.total = self.store.count_occurrences(
                    card_id, self.source.currentData()
                )
                self.rows = self.store.list_occurrences(
                    card_id,
                    self.source.currentData(),
                    limit=self.PAGE_SIZE,
                    offset=self.offset,
                )
            except Exception as error:
                QMessageBox.warning(self, "Bağlamlar", str(error))
                self.total = 0
                self.rows = []

        word = next(
            (word for word in self.words if word.id == card_id),
            None,
        )
        if word is None:
            self.summary.setText("Bir kalıp seç.")
        else:
            scope = (
                "Seçili filmde / oturumda"
                if self.source.currentData() is not None
                else "Bütün kayıtlı kaynaklarda"
            )
            self.summary.setText(
                f"{word.term} — {word.meaning}\n"
                f"{scope} {self.total} kullanım kaydı."
            )

        self.table.blockSignals(True)
        self.table.setRowCount(len(self.rows))

        for index, occurrence in enumerate(self.rows):
            values = (
                occurrence["source_name"],
                str(occurrence["subtitle_index"] + 1),
                occurrence["matched_text"],
                occurrence["current_text"],
            )
            for column, value in enumerate(values):
                item = QTableWidgetItem(value)
                item.setToolTip(value)
                self.table.setItem(index, column, item)

        self.table.blockSignals(False)
        self.previous_button.setEnabled(self.offset > 0)
        self.next_button.setEnabled(
            self.offset + len(self.rows) < self.total
        )

        if self.rows:
            self.page_label.setText(
                f"{self.offset + 1}–{self.offset + len(self.rows)}"
                f" / {self.total}"
            )
            self.table.setCurrentCell(0, 0)
            self.show_context()
        else:
            self.page_label.setText("0 kayıt")
            self.context.setPlainText(
                "Bu kalıp için seçili kaynakta kayıt yok.\n\n"
                "Film izlenirken bulunan kullanımlar burada birikir."
            )
            self.ai_button.setEnabled(False)
            self.ai_panel.setPlainText(_AI_PLACEHOLDER)

    def show_context(self, *_args):
        index = self.table.currentRow()
        if index < 0 or index >= len(self.rows):
            return

        occurrence = self.rows[index]
        previous = occurrence["previous_text"]
        following = occurrence["next_text"]

        self.context.setPlainText(
            "ÖNCEKİ\n"
            + (previous if previous is not None else "Önceki satır yok.")
            + "\n\nMEVCUT\n"
            + occurrence["current_text"]
            + "\n\nSONRAKİ\n"
            + (
                following if following is not None
                else "Sonraki satır yok veya henüz okunmadı."
            )
            + "\n\nEŞLEŞEN PARÇA\n"
            + occurrence["matched_text"]
        )

        self.ai_button.setEnabled(True)
        self.ai_panel.setPlainText(_AI_PLACEHOLDER)

    def request_ai_analysis(self):
        index = self.table.currentRow()
        if index < 0 or index >= len(self.rows):
            return

        occurrence = self.rows[index]
        word = next(
            (word for word in self.words if word.id == occurrence["card_id"]),
            None,
        )
        if word is None:
            return

        try:
            cached = self.store.get_ai_analysis(occurrence["id"])
            if cached is None:
                result = self.analyzer.analyze(occurrence, word)
                self.store.save_ai_analysis(
                    occurrence["id"],
                    result.provider,
                    result.generated_at,
                    {
                        "meaning_in_context": result.meaning_in_context,
                        "grammar_note": result.grammar_note,
                        "idiom_note": result.idiom_note,
                        "similar_examples": result.similar_examples,
                    },
                )
                cached = self.store.get_ai_analysis(occurrence["id"])
        except Exception as error:
            QMessageBox.warning(self, "AI analizi", str(error))
            return

        self._render_ai_analysis(cached)

    def _render_ai_analysis(self, data):
        lines = [
            f"Sağlayıcı: {data['provider']}",
            "",
            "ANLAM (bu bağlamda)",
            data.get("meaning_in_context") or "—",
        ]

        if data.get("grammar_note"):
            lines += ["", "DİLBİLGİSİ", data["grammar_note"]]

        if data.get("idiom_note"):
            lines += ["", "DEYİM / KALIP NOTU", data["idiom_note"]]

        examples = data.get("similar_examples") or []
        if examples:
            lines += ["", "BENZER ÖRNEKLER"]
            lines += [f"• {example}" for example in examples]

        self.ai_panel.setPlainText("\n".join(lines))

    def previous_page(self):
        self.offset = max(0, self.offset - self.PAGE_SIZE)
        self.load_page()

    def next_page(self):
        if self.offset + self.PAGE_SIZE < self.total:
            self.offset += self.PAGE_SIZE
            self.load_page()
