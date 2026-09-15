"""Uygulama kapalıyken çalıştırın: python baglam_guncelle.py"""
from __future__ import annotations

import ast
import shutil
import textwrap

from datetime import datetime
from pathlib import Path


ROOT = Path(__file__).resolve().parent
PACKAGE = ROOT / "kalip_pusulasi"
MARKER = "# CONTEXT_WINDOW_MIGRATION_V1"


TRACKER_CODE = r'''
"""Occurrence akışı ve FIFO gösterim kuyruğu. SQL, Store içindedir."""
from __future__ import annotations

import math

from collections import deque
from itertools import islice

from .core import find_matches, text_key


class OccurrenceTracker:
    def __init__(self, store, dwell=12):
        self.store = store
        self.dwell = dwell
        self.pending = deque()
        self.last_shown = -math.inf
        self._live_source = None
        self._live_index = -1
        self._live_key = None

    def register_subtitles(self, name, cues, source_key=None):
        return self.store.register_subtitles(
            name, cues, source_key=source_key
        )

    def start_live_source(self, name="Canlı film oturumu"):
        source_id = self.store.create_live_source(name)
        self._live_source = source_id
        self._live_index = -1
        self._live_key = None
        return source_id

    def end_live_source(self):
        self._live_source = None
        self._live_index = -1
        self._live_key = None

    def reconcile(self, words):
        active = {word.id: word for word in words if not word.known}
        retained = [
            (active[word.id], text, queued_at)
            for word, text, queued_at in self.pending
            if word.id in active
        ]
        self.pending.clear()
        self.pending.extend(retained)

    def _enqueue(self, inserted, words, now):
        self.reconcile(words)

        for word, sentence in inserted:
            if word.known:
                continue

            first_ten = {
                queued_word.id
                for queued_word, _, _ in islice(self.pending, 10)
            }
            if word.id not in first_ten:
                self.pending.append((word, sentence, now))

    def process_subtitle(self, source_id, index, words, now):
        words = list(words)
        inserted = self.store.record_subtitle_occurrences(
            source_id, index, words
        )
        self._enqueue(inserted, words, now)
        return len(inserted)

    def feed(self, text, words, now):
        key = text_key(text)

        if not key:
            self._live_key = None
            return 0

        if key == self._live_key:
            return 0

        if self._live_source is None:
            self.start_live_source()

        words = list(words)
        index = self._live_index + 1
        inserted = self.store.record_live_segment(
            self._live_source, index, text, words
        )

        self._live_index = index
        self._live_key = key
        self._enqueue(inserted, words, now)
        return len(inserted)

    def pop(self, now, active_ids):
        while (
            self.pending
            and self.pending[0][0].id not in active_ids
        ):
            self.pending.popleft()

        if not self.pending or now - self.last_shown < self.dwell:
            return None

        word, sentence, _ = self.pending.popleft()
        self.last_shown = now
        return word, sentence

    def reset(self):
        self.pending.clear()
        self.last_shown = -math.inf

    def count_occurrences(self, card_id, source_id=None):
        return self.store.count_occurrences(card_id, source_id)

    def list_occurrences(
        self, card_id, source_id=None, limit=50, offset=0
    ):
        return self.store.list_occurrences(
            card_id, source_id, limit, offset
        )

    def get_occurrence(self, occurrence_id):
        return self.store.get_occurrence(occurrence_id)
'''


STORE_EXTRA = r'''
    def create_live_source(self, name):
        with self.db:
            cursor = self.db.execute(
                """
                INSERT INTO subtitle_source(source_key, name, kind)
                VALUES (?, ?, 'live')
                """,
                (f"live:{uuid.uuid4().hex}", name),
            )
            return cursor.lastrowid

    def record_subtitle_occurrences(self, source_id, index, words):
        with self.db:
            return self._record_occurrences(source_id, index, words)

    def record_live_segment(self, source_id, index, text, words):
        with self.db:
            self.db.execute(
                """
                INSERT INTO subtitle_segment(
                    source_id, subtitle_index, text
                )
                VALUES (?, ?, ?)
                """,
                (source_id, index, text),
            )

            if index > 0:
                self.db.execute(
                    """
                    UPDATE card_occurrence
                    SET next_text=?
                    WHERE source_id=? AND subtitle_index=?
                    """,
                    (text, source_id, index - 1),
                )

            return self._record_occurrences(
                source_id, index, words
            )

    def list_occurrence_sources(self):
        cursor = self.db.execute(
            """
            SELECT
                source.id,
                source.name,
                source.kind,
                source.created_at,
                COUNT(occurrence.id) AS occurrence_count
            FROM subtitle_source AS source
            JOIN card_occurrence AS occurrence
              ON occurrence.source_id=source.id
            GROUP BY source.id
            ORDER BY source.id DESC
            """
        )
        return self._dict_rows(cursor)
'''


DIALOG_CODE = r'''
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


class ContextWindow(QDialog):
    PAGE_SIZE = 50

    def __init__(self, store, parent=None):
        super().__init__(parent)
        self.store = store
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

    def previous_page(self):
        self.offset = max(0, self.offset - self.PAGE_SIZE)
        self.load_page()

    def next_page(self):
        if self.offset + self.PAGE_SIZE < self.total:
            self.offset += self.PAGE_SIZE
            self.load_page()
'''


APP_METHOD = r'''
    def show_contexts(self, _checked=False):
        if getattr(self, "_contexts_window", None) is None:
            self._contexts_window = ContextWindow(self.store, self)

        card_id = self.current.id if self.current else None
        self._contexts_window.reload(card_id)
        self._contexts_window.show()
        self._contexts_window.raise_()
        self._contexts_window.activateWindow()
'''


def class_node(source, name):
    tree = ast.parse(source)
    return next(
        (
            node for node in tree.body
            if isinstance(node, ast.ClassDef) and node.name == name
        ),
        None,
    )


def method_node(source, class_name, name):
    cls = class_node(source, class_name)
    if cls is None:
        raise ValueError(f"{class_name} sınıfı bulunamadı.")

    method = next(
        (
            node for node in cls.body
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
            and node.name == name
        ),
        None,
    )
    if method is None:
        raise ValueError(f"{class_name}.{name} bulunamadı.")
    return method


def extract(source, node):
    first_line = min(
        [node.lineno]
        + [decorator.lineno for decorator in node.decorator_list]
    )
    lines = source.splitlines(keepends=True)
    return textwrap.dedent(
        "".join(lines[first_line - 1:node.end_lineno])
    ).rstrip()


def top_level(source, name):
    node = next(
        (
            node for node in ast.parse(source).body
            if isinstance(node, (ast.FunctionDef, ast.ClassDef))
            and node.name == name
        ),
        None,
    )
    if node is None:
        raise ValueError(f"Tracker içinde {name} bulunamadı.")
    return extract(source, node)


def insert_imports(source, imports):
    tree = ast.parse(source)
    futures = [
        node for node in tree.body
        if isinstance(node, ast.ImportFrom)
        and node.module == "__future__"
    ]

    if futures:
        line = futures[-1].end_lineno
    elif (
        tree.body
        and isinstance(tree.body[0], ast.Expr)
        and isinstance(tree.body[0].value, ast.Constant)
        and isinstance(tree.body[0].value.value, str)
    ):
        line = tree.body[0].end_lineno
    else:
        line = 0

    lines = source.splitlines(keepends=True)
    lines.insert(line, "\n" + imports.strip() + "\n")
    return "".join(lines)


def append_class_methods(source, class_name, code):
    cls = class_node(source, class_name)
    if cls is None:
        raise ValueError(f"{class_name} bulunamadı.")

    lines = source.splitlines(keepends=True)
    lines.insert(cls.end_lineno, "\n" + code.rstrip() + "\n")
    return "".join(lines)


def append_to_method(source, class_name, name, code):
    method = method_node(source, class_name, name)
    lines = source.splitlines(keepends=True)
    lines.insert(
        method.end_lineno,
        "\n" + textwrap.indent(textwrap.dedent(code).strip(), "        ")
        + "\n",
    )
    return "".join(lines)


def prepend_to_method(source, class_name, name, code):
    method = method_node(source, class_name, name)
    line = method.body[0].lineno - 1
    lines = source.splitlines(keepends=True)
    lines.insert(
        line,
        textwrap.indent(textwrap.dedent(code).strip(), "        ") + "\n",
    )
    return "".join(lines)


def main():
    paths = {
        "core": PACKAGE / "core.py",
        "storage": PACKAGE / "storage.py",
        "tracker": PACKAGE / "occurrence_tracker.py",
        "app": PACKAGE / "app.py",
    }

    for path in paths.values():
        if not path.is_file():
            raise ValueError(f"Dosya bulunamadı: {path}")

    originals = {
        key: path.read_text(encoding="utf-8")
        for key, path in paths.items()
    }

    if MARKER in originals["app"]:
        print("Bu güncelleme zaten uygulanmış.")
        return

    tracker = originals["tracker"]

    # Önceki mesajdaki tam tracker sürümünü bekliyoruz.
    for name in (
        "_create_schema",
        "register_subtitles",
        "_record",
        "_dict_rows",
        "count_occurrences",
        "list_occurrences",
        "get_occurrence",
    ):
        method_node(tracker, "OccurrenceTracker", name)

    init = method_node(tracker, "OccurrenceTracker", "__init__")
    arguments = [argument.arg for argument in init.args.args]
    if len(arguments) < 2 or arguments[1] != "store":
        raise ValueError(
            "Bu script OccurrenceTracker(store, dwell=12) sürümünü bekliyor."
        )

    core = originals["core"]
    existing_names = {
        node.name for node in ast.parse(core).body
        if isinstance(node, (ast.FunctionDef, ast.ClassDef))
    }
    matching_names = ("clean", "text_key", "Match", "find_matches")

    for name in matching_names:
        if name in existing_names:
            raise ValueError(
                f"core.py içinde {name} zaten var. "
                "Çakışmayı önlemek için hiçbir dosya değiştirilmedi."
            )

    # Mevcut kullanılan matcher'ı aynen core.py içine taşı.
    for name in matching_names:
        core += "\n\n" + top_level(tracker, name) + "\n"

    storage = originals["storage"]
    store_class = class_node(storage, "Store")
    existing_store_methods = {
        node.name for node in store_class.body
        if isinstance(node, ast.FunctionDef)
    }

    moved = {
        "_create_schema": "_create_occurrence_schema",
        "register_subtitles": "register_subtitles",
        "_record": "_record_occurrences",
        "_dict_rows": "_dict_rows",
        "count_occurrences": "count_occurrences",
        "list_occurrences": "list_occurrences",
        "get_occurrence": "get_occurrence",
    }

    added_names = set(moved.values()) | {
        "create_live_source",
        "record_subtitle_occurrences",
        "record_live_segment",
        "list_occurrence_sources",
    }
    conflicts = existing_store_methods & added_names
    if conflicts:
        raise ValueError(
            "storage.py içinde bu metotlar zaten var: "
            + ", ".join(sorted(conflicts))
        )

    copied = []
    for old_name, new_name in moved.items():
        method = method_node(tracker, "OccurrenceTracker", old_name)
        code = extract(tracker, method)
        code = code.replace(
            f"def {old_name}(",
            f"def {new_name}(",
            1,
        )
        copied.append(textwrap.indent(code, "    "))

    storage = insert_imports(
        storage,
        "import hashlib\nimport uuid\nfrom .core import find_matches",
    )
    storage = append_to_method(
        storage,
        "Store",
        "__init__",
        "self._create_occurrence_schema()",
    )
    storage = append_class_methods(
        storage,
        "Store",
        "\n\n".join(copied) + "\n" + STORE_EXTRA,
    )
    storage = storage.replace(
        '"""Local SQLite persistence; never stores captured text or images."""',
        '"""Local SQLite storage for cards and subtitle contexts; no images."""',
    )

    app_source = originals["app"]
    method_node(app_source, "MainWindow", "build_ui")
    method_node(app_source, "MainWindow", "closeEvent")

    if "def show_contexts(" in app_source:
        raise ValueError("app.py içinde show_contexts zaten var.")

    app_source = insert_imports(
        app_source,
        "from .contexts_window import ContextWindow",
    )
    app_source = append_to_method(
        app_source,
        "MainWindow",
        "build_ui",
        '''
        context_menu = self.menuBar().addMenu("Bağlamlar")
        context_action = context_menu.addAction("Film bağlamlarını aç")
        context_action.triggered.connect(self.show_contexts)
        ''',
    )
    app_source = prepend_to_method(
        app_source,
        "MainWindow",
        "closeEvent",
        '''
        context_window = getattr(self, "_contexts_window", None)
        if context_window is not None:
            context_window.close()
        ''',
    )
    app_source = append_class_methods(
        app_source, "MainWindow", APP_METHOD
    )
    app_source += "\n" + MARKER + "\n"

    outputs = {
        paths["core"]: core,
        paths["storage"]: storage,
        paths["tracker"]: textwrap.dedent(TRACKER_CODE).lstrip(),
        paths["app"]: app_source,
        PACKAGE / "contexts_window.py":
            textwrap.dedent(DIALOG_CODE).lstrip(),
    }

    # Yazmadan önce bütün üretilen Python dosyalarını derle.
    for path, content in outputs.items():
        compile(content, str(path), "exec")

    backup = ROOT / (
        "baglam_kod_yedegi_"
        + datetime.now().strftime("%Y%m%d_%H%M%S_%f")
    )
    backup.mkdir()

    previous = {}
    for path in outputs:
        if path.exists():
            previous[path] = path.read_bytes()
            shutil.copy2(path, backup / path.name)
        else:
            previous[path] = None

    try:
        for path, content in outputs.items():
            temporary = path.with_name(path.name + ".context-update.tmp")
            temporary.write_text(content, encoding="utf-8")
            temporary.replace(path)
    except Exception:
        for path, content in previous.items():
            if content is None:
                path.unlink(missing_ok=True)
            else:
                path.write_bytes(content)
        raise

    print("Güncelleme tamamlandı.")
    print(f"Kod yedeği: {backup}")
    print("Şimdi main_guncel.py dosyasını çalıştır.")
    print("Menü: Bağlamlar → Film bağlamlarını aç")
    print("Mevcut veritabanı ve occurrence kayıtları silinmedi.")


if __name__ == "__main__":
    try:
        main()
    except Exception as error:
        print(f"Güncelleme tamamlanamadı: {error}")
        raise SystemExit(1)