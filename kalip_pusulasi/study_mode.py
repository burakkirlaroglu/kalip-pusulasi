"""Study Mode: full-page learning presentation for Subtitle Tracker hits.

This module adds a richer *presentation* on top of the existing capture /
matching / OccurrenceTracker pipeline — it does not reimplement matching,
storage, or known-card logic. `StudyModeController` is intentionally Qt-free:
it holds a small in-memory history of previously-displayed learning hits so
"Önceki Kelime" can revisit them without mutating OccurrenceTracker's own
pending queue. This history is never persisted.

Each history entry pairs a `Word` with a `ContextAnalysisRequest` — a frozen
snapshot of the previous/current/next subtitle at the moment the hit was
shown. This is what "AI ile bağlamı açıkla" sends to the AI provider, so a
request always describes the occurrence that produced the card, never
whatever subtitle happens to be live when the button is clicked.

This module never talks to Store or the network directly: AI provider
selection, cache lookups, and the actual provider call all live in
MainWindow, reached via the `provider_changed` / `analyze_requested` /
`next_requested` / `known_requested` signals below.
"""
from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QComboBox,
    QHBoxLayout,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from .widgets import ContextSnapshotView, LearningCardView, SubtitleContextPanel, button, label

_MAX_HISTORY = 200


class StudyModeController:
    """Presentation-only history above OccurrenceTracker's pending queue."""

    def __init__(self):
        self.history: list[tuple[object, object]] = []  # (Word, ContextAnalysisRequest)
        self.index: int = -1

    def current(self):
        if 0 <= self.index < len(self.history):
            return self.history[self.index]
        return None

    def append(self, word, context_request):
        """Record a hit without moving the viewing pointer."""
        self.history.append((word, context_request))
        if len(self.history) > _MAX_HISTORY:
            self.history.pop(0)
            if self.index >= 0:
                self.index -= 1

    def show_newest(self, word, context_request):
        """Record a hit and jump the viewing pointer to it."""
        self.append(word, context_request)
        self.index = len(self.history) - 1

    def at_newest(self) -> bool:
        return self.index >= len(self.history) - 1

    def go_previous(self):
        if self.index > 0:
            self.index -= 1
        return self.current()

    def go_forward_in_history(self):
        if self.index < len(self.history) - 1:
            self.index += 1
        return self.current()

    def reset(self):
        self.history.clear()
        self.index = -1


class AIAnalysisPanel(QWidget):
    """Renders an optional FİLM BAĞLAMI (Context Snapshot) section followed
    by the existing AI analysis result — or a neutral placeholder when none
    has been requested yet for the current hit. Visually secondary to the
    curated `LearningCardView` above it — this is additional context-specific
    explanation, not the primary learning source.

    The Context Snapshot is purely additive: it is inserted above the
    existing AI content, which is otherwise rendered exactly as before.
    """

    def __init__(self):
        super().__init__()
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(10)

        self.context_view = ContextSnapshotView()
        self.context_view.setVisible(False)
        outer.addWidget(self.context_view)

        self._content = QWidget()
        content_layout = QVBoxLayout(self._content)
        content_layout.setContentsMargins(0, 0, 0, 0)
        content_layout.setSpacing(6)
        outer.addWidget(self._content)

        self.reset()

    def _update_context(self, request):
        if request is None:
            self.context_view.setVisible(False)
            return
        self.context_view.set_snapshot(
            request.previous_subtitle, request.current_subtitle, request.next_subtitle,
            request.match_start, request.match_end,
        )
        self.context_view.setVisible(True)

    def _clear_content(self):
        layout = self._content.layout()
        while layout.count():
            item = layout.takeAt(0)
            widget = item.widget()
            if widget is not None:
                widget.deleteLater()

    def reset(self):
        self.context_view.setVisible(False)
        self._clear_content()
        placeholder = label(
            "Bu kullanım için AI açıklaması iste: yukarıdaki düğmeye bas.",
            "subtitle",
        )
        self._content.layout().addWidget(placeholder)

    def show_error(self, message: str, request=None):
        self._update_context(request)
        self._clear_content()
        error_label = label(message)
        error_label.setStyleSheet("color:#e07a5f;")
        self._content.layout().addWidget(error_label)

    def show_result(self, result, request=None):
        self._update_context(request)
        self._clear_content()
        layout = self._content.layout()

        def add_block(heading, text):
            if not text:
                return
            heading_label = label(heading.upper())
            heading_label.setStyleSheet("font-weight:700; color:#f6c85f; letter-spacing:1px;")
            layout.addWidget(heading_label)
            layout.addWidget(label(text))

        add_block("Bu bağlamdaki anlamı", result.contextual_meaning)
        add_block("Dilbilgisi", result.grammar_role)
        add_block("Neden böyle kullanılıyor / kalıp türü", result.pattern_or_type)
        add_block("Türkçe açıklama", result.explanation_tr)
        add_block("Karıştırılmaması gereken yapı", result.confusion_note)

        if result.examples:
            examples_heading = label("ÖRNEKLER")
            examples_heading.setStyleSheet("font-weight:700; color:#f6c85f; letter-spacing:1px;")
            layout.addWidget(examples_heading)
            for example in result.examples:
                layout.addWidget(label(example.english))
                if example.turkish:
                    turkish_label = label(example.turkish)
                    turkish_label.setStyleSheet("color:#8190a0;")
                    layout.addWidget(turkish_label)


class StudyModeWindow(QWidget):
    """Dedicated top-level learning workspace: subtitle context, the active
    learning card, AI context analysis, and navigation. Owns only
    presentation/history state — matching, storage, provider selection, and
    known-card behavior all live in MainWindow.

    This is a separate window (not a tab, not a modal dialog, not a Tool
    utility panel) so it can stay open side-by-side with the main window
    while Subtitle Tracker keeps running — mirrors how `FloatingCard` is
    already owned and kept alive by MainWindow for its whole lifetime.
    """

    next_requested = Signal()
    known_requested = Signal()
    provider_changed = Signal(str)
    analyze_requested = Signal()

    def __init__(self, parent=None):
        super().__init__(parent, Qt.WindowType.Window)
        self.setWindowTitle("Kalıp Pusulası · Tam Sayfa Çalışma")
        self.controller = StudyModeController()

        available = self.screen().availableGeometry()
        self.resize(
            min(1200, available.width() - 80),
            min(900, available.height() - 100),
        )

        outer = QVBoxLayout(self)
        outer.setContentsMargins(20, 18, 20, 18)
        outer.setSpacing(14)

        self.subtitle_panel = SubtitleContextPanel()
        outer.addWidget(self.subtitle_panel)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        outer.addWidget(scroll, 1)

        content = QWidget()
        scroll.setWidget(content)
        content_layout = QVBoxLayout(content)
        content_layout.setContentsMargins(0, 0, 12, 12)
        content_layout.setSpacing(12)

        self.status_label = label("", "subtitle")
        content_layout.addWidget(self.status_label)

        self.card_view = LearningCardView()
        content_layout.addWidget(self.card_view)

        content_layout.addWidget(label("AI BAĞLAM ANALİZİ", "sectionTitle"))

        provider_row = QHBoxLayout()
        provider_row.addWidget(label("AI Sağlayıcı:"))
        self.provider_combo = QComboBox()
        self.provider_combo.currentIndexChanged.connect(self._on_provider_combo_changed)
        provider_row.addWidget(self.provider_combo)
        self.provider_model_label = label("")
        provider_row.addWidget(self.provider_model_label)
        self.provider_status_label = label("")
        provider_row.addWidget(self.provider_status_label)
        provider_row.addStretch(1)
        content_layout.addLayout(provider_row)

        self.analyze_button = button("AI ile bağlamı açıkla", self._on_analyze_clicked)
        self.analyze_button.setEnabled(False)
        content_layout.addWidget(self.analyze_button)

        self.ai_loading_label = label("AI analiz ediliyor…", "subtitle")
        self.ai_loading_label.setVisible(False)
        content_layout.addWidget(self.ai_loading_label)

        self.ai_panel = AIAnalysisPanel()
        content_layout.addWidget(self.ai_panel)

        content_layout.addStretch(1)

        nav = QHBoxLayout()
        self.previous_button = button("← Önceki", self._on_previous_clicked)
        self.known_button = button("Biliyorum", self._on_known_clicked)
        self.next_button = button("Sonraki →", self._on_next_clicked, primary=True)
        nav.addWidget(self.previous_button)
        nav.addWidget(self.known_button)
        nav.addWidget(self.next_button)
        outer.addLayout(nav)

        self._render_current()

    # -- subtitle context (independent of the active learning hit) --------

    def set_subtitle_context(self, previous_text, current_html, next_text, status):
        self.subtitle_panel.set_context(previous_text, current_html, next_text, status)

    # -- active learning hit -----------------------------------------------

    def show_hit(self, word, context_request):
        """Explicitly display a hit as the newest (initial open / manual
        advance onto a freshly-popped item). Does not itself pop anything
        from the match queue."""
        self.controller.show_newest(word, context_request)
        self._render_current()

    def note_background_hit(self, word, context_request):
        """A new match arrived naturally (dwell-driven, feeding Mini Mode).
        Recorded into history so "Sonraki" can reach it, but the visible
        card is intentionally left unchanged — the user's current reading
        must not be interrupted."""
        self.controller.append(word, context_request)

    def ensure_started(self, fallback_word=None, fallback_request=None):
        """If nothing has been shown yet, jump to the newest recorded hit,
        or to the given fallback (Mini Mode's currently displayed card)."""
        if self.controller.current() is not None:
            return
        if self.controller.history:
            self.controller.index = len(self.controller.history) - 1
        elif fallback_word is not None:
            self.controller.show_newest(fallback_word, fallback_request)
        self._render_current()

    def _render_current(self):
        current = self.controller.current()
        word = current[0] if current else None
        self.card_view.update_word(word)
        self.previous_button.setEnabled(self.controller.index > 0)
        self.known_button.setEnabled(word is not None)
        self.analyze_button.setEnabled(word is not None)
        self.ai_panel.reset()

        if word is None:
            self.status_label.setText(
                "Henüz bir eşleşme yok. Altyazı izlenirken burada dolacak."
            )
        else:
            position = self.controller.index + 1
            total = len(self.controller.history)
            self.status_label.setText(f"Eşleşme {position} / {total}")

    def _on_previous_clicked(self):
        self.controller.go_previous()
        self._render_current()

    def advance(self):
        """Move to the next hit: forward through already-fetched history
        first, only reaching into the live queue once truly at the frontier.
        Used by both the "Sonraki" button and the "Biliyorum" action, so
        marking a card known never skips over unseen history."""
        if not self.controller.at_newest():
            self.controller.go_forward_in_history()
            self._render_current()
            return
        self.next_requested.emit()

    def _on_next_clicked(self):
        self.advance()

    def _on_known_clicked(self):
        self.known_requested.emit()

    # -- AI provider / analysis --------------------------------------------

    def refresh_provider_status(self, statuses, selected_key):
        self.provider_combo.blockSignals(True)
        self.provider_combo.clear()
        for status in statuses:
            self.provider_combo.addItem(status.label, status.key)
        index = self.provider_combo.findData(selected_key)
        self.provider_combo.setCurrentIndex(max(0, index))
        self.provider_combo.blockSignals(False)

        active_key = self.provider_combo.currentData()
        active_status = next((s for s in statuses if s.key == active_key), None)
        if active_status is not None:
            self._update_status_display(active_status)

    def _update_status_display(self, status):
        self.provider_model_label.setText(f"Model: {status.model}")
        if status.configured:
            self.provider_status_label.setText("● Hazır")
            self.provider_status_label.setStyleSheet("color:#59c46b;")
        else:
            self.provider_status_label.setText("○ Yapılandırılmamış")
            self.provider_status_label.setStyleSheet("color:#e07a5f;")

    def selected_provider(self):
        return self.provider_combo.currentData()

    def _on_provider_combo_changed(self, _index):
        key = self.provider_combo.currentData()
        if key is not None:
            self.provider_changed.emit(key)

    def _on_analyze_clicked(self):
        self.analyze_requested.emit()

    def set_ai_loading(self, loading: bool):
        self.analyze_button.setEnabled(not loading and self.controller.current() is not None)
        self.ai_loading_label.setVisible(loading)

    def render_ai_result(self, result, request=None):
        self.ai_panel.show_result(result, request)

    def show_ai_error(self, message: str, request=None):
        self.ai_panel.show_error(message, request)
