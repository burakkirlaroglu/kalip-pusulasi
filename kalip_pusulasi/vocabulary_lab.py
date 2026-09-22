"""Kelime Laboratuvarı (Vocabulary Lab): category-based active-recall practice.

Deliberately independent of Hızlı tekrar / RecallDeck — this tab keeps its own
random-draw state and never touches core.RecallDeck. No spaced repetition, no
streaks, no stats: pressing a button draws a random non-"known" card.

Word Family and Related Usages are read directly from the current card
(`Word.word_family` / `Word.related_usages`) — both are reference data
embedded on the card itself; neither ever creates new rows in the user's
vocabulary store.
"""
from __future__ import annotations

import random

from PySide6.QtWidgets import (
    QComboBox,
    QHBoxLayout,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from .widgets import Card, RelatedUsagesSection, WordFamilySection, button, label

# Sentinel stored as combo-box item data to request the is_phrase filter,
# distinct from any real category string (including "").
_PHRASE_FILTER = "__phrase__"

_CATEGORIES = (
    ("Tümü", None),
    ("Fiil (Verb)", "verb"),
    ("İsim (Noun)", "noun"),
    ("Sıfat (Adjective)", "adjective"),
    ("Zarf (Adverb)", "adverb"),
    ("Kalıp / Öbek (Phrase)", _PHRASE_FILTER),
)


class VocabularyLabTab(QWidget):
    def __init__(self, store, parent=None):
        super().__init__(parent)
        self.store = store
        self.current = None
        self.revealed = False
        self._previous_id = None

        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        outer.addWidget(scroll)

        content = QWidget()
        scroll.setWidget(content)

        layout = QVBoxLayout(content)
        layout.setContentsMargins(0, 0, 12, 12)
        layout.setSpacing(12)

        layout.addWidget(label(
            "Kategoriye göre rastgele kart çek, anlamı hatırlamaya çalış.",
            "subtitle",
        ))

        controls = QHBoxLayout()
        controls.addWidget(label("Kategori:"))
        self.category_combo = QComboBox()
        for text, value in _CATEGORIES:
            self.category_combo.addItem(text, value)
        self.category_combo.currentIndexChanged.connect(self._category_changed)
        controls.addWidget(self.category_combo, 1)
        layout.addLayout(controls)

        self.status = label("Başlamak için bir kart getir.", "subtitle")
        layout.addWidget(self.status)

        layout.addWidget(button("Kart getir", self.draw_card, primary=True))

        self.card = Card()
        self.card.reveal.connect(self.toggle_answer)
        self.card.known.connect(self.mark_known)
        self.card.again.connect(self.draw_card)
        layout.addWidget(self.card)

        self.family_section = WordFamilySection()
        layout.addWidget(self.family_section)

        self.usages_section = RelatedUsagesSection()
        layout.addWidget(self.usages_section)

        layout.addStretch(1)

    def _category_changed(self, _index=0):
        self._previous_id = None
        self.current = None
        self.revealed = False
        self.status.setText("Başlamak için bir kart getir.")
        self.render_card()

    def _pool(self):
        selection = self.category_combo.currentData()
        if selection == _PHRASE_FILTER:
            words = [word for word in self.store.words() if word.is_phrase]
        elif selection:
            words = self.store.words(category=selection)
        else:
            words = self.store.words()
        return [word for word in words if not word.known]

    def draw_card(self):
        pool = self._pool()
        if not pool:
            self.current = None
            self.revealed = False
            self.status.setText(
                "Aktif kart kalmadı. Kelimelerim'den kartları geri alabilirsin."
            )
            self.render_card()
            return

        choices = pool
        if len(pool) > 1 and self._previous_id is not None:
            choices = [word for word in pool if word.id != self._previous_id] or pool

        self.current = random.choice(choices)
        self._previous_id = self.current.id
        self.revealed = False
        self.status.setText(f"{len(pool)} aktif kart arasından rastgele seçildi.")
        self.render_card()

    def toggle_answer(self):
        if self.current is None:
            return
        self.revealed = not self.revealed
        self.render_card()

    def mark_known(self):
        if self.current is None:
            return
        self.store.set_known(self.current.id, True)
        self.draw_card()

    def render_card(self):
        self.card.update_word(self.current, self.revealed, "")

        word_family = self.current.word_family if self.current and self.revealed else {}
        related_usages = self.current.related_usages if self.current and self.revealed else []
        current_term = self.current.term if self.current else ""
        self.family_section.set_word_family(word_family, current_term)
        self.usages_section.set_related_usages(related_usages)
