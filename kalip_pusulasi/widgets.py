"""Small shared Qt widgets/helpers reused by MainWindow and additive tabs
(e.g. Vocabulary Lab) without creating a circular import with app.py."""
from __future__ import annotations

import html

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from .core import FAMILY_ROLES, normalize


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
        self.term = label("", "term")
        self.meaning = label("", "meaning")
        self.explanation = label()
        self.example = label()
        self.translation = label()
        self.quote = label()

        for widget in (
            self.tag,
            self.term,
            self.meaning,
            self.explanation,
            self.example,
            self.translation,
            self.quote,
        ):
            widget.setTextInteractionFlags(
                Qt.TextInteractionFlag.TextSelectableByMouse
            )
            layout.addWidget(widget)

        self.reveal_button = button("Anlamı göster", self.reveal.emit)
        self.again_button = button("Tekrar", self.again.emit)
        self.known_button = button("Biliyorum ✓", self.known.emit)

        layout.addLayout(
            row(self.reveal_button, self.again_button, self.known_button)
        )
        self.update_word(None, False, "")

    def update_word(self, word, revealed, quote):
        for widget in (
            self.reveal_button,
            self.again_button,
            self.known_button,
        ):
            widget.setEnabled(word is not None)

        self.term.setText(word.term if word else "Bir kalıp, yeni bir cümle.")

        if word is None:
            meaning = "Hızlı tekrar ile başla veya film penceresini seç."
        elif revealed:
            meaning = word.meaning or "Türkçe anlam henüz eklenmedi."
        else:
            meaning = "Türkçesi aklına geliyor mu?"

        self.meaning.setText(meaning)
        self.explanation.setText(
            (word.explanation or "Açıklamayı Kelimelerim'den ekleyebilirsin.")
            if word and revealed else ""
        )
        self.example.setText(word.example if word and revealed else "")
        self.translation.setText(word.translation if word and revealed else "")
        self.quote.setText(
            f'Filmde: “{quote[:500]}”' if word and quote else ""
        )
        self.reveal_button.setText(
            "Anlamı gizle" if revealed else "Anlamı göster"
        )


class FamilyMemberCard(QFrame):
    """One grammatical-role mini-card inside a Word Family section."""

    def __init__(self, role: str, member: dict, is_current: bool = False):
        super().__init__()
        border = "#f6c85f" if is_current else "#46515f"
        background = "#2a2712" if is_current else "#1d232b"
        self.setStyleSheet(
            f"QFrame {{ border: 2px solid {border}; border-radius: 10px; background: {background}; }}"
        )

        layout = QVBoxLayout(self)
        layout.setContentsMargins(14, 12, 14, 12)
        layout.setSpacing(4)

        role_label = label(role.upper())
        role_label.setStyleSheet("font-weight:700; letter-spacing:1px; color:#f6c85f; border:none;")
        layout.addWidget(role_label)

        term_label = label(member["term"])
        term_label.setStyleSheet("font-size:19px; font-weight:700; border:none;")
        layout.addWidget(term_label)

        if member.get("meaning"):
            meaning_label = label(member["meaning"])
            meaning_label.setStyleSheet("border:none;")
            layout.addWidget(meaning_label)

        if member.get("example"):
            example_label = label(f"“{member['example']}”")
            example_label.setStyleSheet("color:#c0c7d0; border:none;")
            layout.addWidget(example_label)

        if member.get("translation"):
            translation_label = label(member["translation"])
            translation_label.setStyleSheet("color:#c0c7d0; border:none;")
            layout.addWidget(translation_label)

        if is_current:
            current_tag = label("◀ Şu an incelediğin kart")
            current_tag.setStyleSheet("font-weight:600; color:#f6c85f; border:none;")
            layout.addWidget(current_tag)


class RelatedUsageCard(QFrame):
    """One usage-pattern mini-card inside a Related Usages section."""

    def __init__(self, usage: dict):
        super().__init__()
        self.setStyleSheet(
            "QFrame { border: 1px solid #46515f; border-radius: 10px; background: #1d232b; }"
        )

        layout = QVBoxLayout(self)
        layout.setContentsMargins(14, 12, 14, 12)
        layout.setSpacing(4)

        title_label = label(usage["title"])
        title_label.setStyleSheet("font-weight:700; color:#f6c85f; border:none;")
        layout.addWidget(title_label)

        pattern_label = label(usage["pattern"])
        pattern_label.setStyleSheet("font-size:16px; font-weight:600; border:none;")
        layout.addWidget(pattern_label)

        if usage.get("meaning"):
            meaning_label = label(usage["meaning"])
            meaning_label.setStyleSheet("border:none;")
            layout.addWidget(meaning_label)

        if usage.get("example"):
            example_label = label(f"“{usage['example']}”")
            example_label.setStyleSheet("color:#c0c7d0; border:none;")
            layout.addWidget(example_label)

        if usage.get("translation"):
            translation_label = label(usage["translation"])
            translation_label.setStyleSheet("color:#c0c7d0; border:none;")
            layout.addWidget(translation_label)


def _clear_layout(layout):
    while layout.count():
        item = layout.takeAt(0)
        widget = item.widget()
        if widget is not None:
            widget.deleteLater()


class WordFamilySection(QWidget):
    """Reusable "Kelime Ailesi" section: a title plus a 2-column grid of
    FamilyMemberCard, built from a card's `word_family` dict. Hides itself
    completely when there is nothing to show. Shared by Vocabulary Lab and
    Study Mode so a future change to this section benefits both screens.
    """

    def __init__(self):
        super().__init__()
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(10)

        self.title = label("KELİME AİLESİ", "sectionTitle")
        layout.addWidget(self.title)

        self.grid = QGridLayout()
        self.grid.setSpacing(10)
        layout.addLayout(self.grid)

        self.set_word_family({}, "")

    def set_word_family(self, word_family: dict, current_term: str):
        _clear_layout(self.grid)

        roles = [role for role in FAMILY_ROLES if word_family.get(role)]
        visible = bool(roles)
        self.title.setVisible(visible)
        self.setVisible(visible)

        current_key = normalize(current_term) if current_term else ""
        for index, role in enumerate(roles):
            member = word_family[role]
            is_current = normalize(member["term"]) == current_key
            card = FamilyMemberCard(role, member, is_current=is_current)
            self.grid.addWidget(card, index // 2, index % 2)


class RelatedUsagesSection(QWidget):
    """Reusable "İlgili Kullanımlar" section: a title plus a 2-column grid of
    RelatedUsageCard, built from a card's `related_usages` list. Hides itself
    completely when empty. Shared by Vocabulary Lab and Study Mode.
    """

    def __init__(self):
        super().__init__()
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(10)

        self.title = label("İLGİLİ KULLANIMLAR", "sectionTitle")
        layout.addWidget(self.title)

        self.grid = QGridLayout()
        self.grid.setSpacing(10)
        layout.addLayout(self.grid)

        self.set_related_usages([])

    def set_related_usages(self, usages: list):
        _clear_layout(self.grid)

        visible = bool(usages)
        self.title.setVisible(visible)
        self.setVisible(visible)

        for index, usage in enumerate(usages):
            card = RelatedUsageCard(usage)
            self.grid.addWidget(card, index // 2, index % 2)


class SubtitleContextPanel(QFrame):
    """Previous / current / next subtitle line. Current is visually dominant;
    previous/next are secondary. Pure presentation — the caller supplies an
    already-highlighted HTML string for `current_html` (reusing the existing
    matcher-based highlighting) rather than this widget doing any matching.
    """

    def __init__(self):
        super().__init__()
        self.setObjectName("subtitleContext")

        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 14, 16, 14)
        layout.setSpacing(6)

        self.status_label = label("", "subtitle")
        layout.addWidget(self.status_label)

        self.previous_label = label("Önceki: —")
        self.previous_label.setStyleSheet("color:#8190a0; font-size:14px; border:none;")
        layout.addWidget(self.previous_label)

        self.current_label = label("Altyazı bekleniyor…")
        self.current_label.setTextFormat(Qt.TextFormat.RichText)
        self.current_label.setStyleSheet("font-size:22px; font-weight:700; border:none;")
        layout.addWidget(self.current_label)

        self.next_label = label("Sonraki: —")
        self.next_label.setStyleSheet("color:#8190a0; font-size:14px; border:none;")
        layout.addWidget(self.next_label)

    def set_context(self, previous_text, current_html, next_text, status):
        self.status_label.setText(status)
        self.previous_label.setText(f"Önceki: {previous_text}" if previous_text else "Önceki: —")
        self.current_label.setText(current_html or "Altyazı bekleniyor…")
        self.next_label.setText(f"Sonraki: {next_text}" if next_text else "Sonraki: —")


def highlight_span(text: str, start: int, end: int) -> str:
    """Wrap the exact [start:end) span of `text` in the same highlight style
    used elsewhere, escaping everything else. Pure string slicing — no
    matching. If the span is missing/invalid, returns the escaped text with
    no highlight at all, rather than guessing which occurrence to mark.
    """
    if start is None or end is None or start < 0 or end <= start or end > len(text):
        return html.escape(text)
    return (
        html.escape(text[:start])
        + '<span style="color:#f6c85f; font-weight:700;">'
        + html.escape(text[start:end])
        + "</span>"
        + html.escape(text[end:])
    )


class ContextSnapshotView(QFrame):
    """The frozen previous/current/next subtitle that produced one specific
    learning hit — not the live, continuously-updating subtitle stream (that
    is SubtitleContextPanel's job). Pure presentation: it receives already-
    resolved text and a match span, and never searches, matches, or knows
    about AI providers. Only the exact analyzed span is highlighted, so
    duplicate occurrences of the same text in one line are never confused.
    """

    def __init__(self):
        super().__init__()
        self.setObjectName("contextSnapshot")
        self.setStyleSheet(
            "QFrame#contextSnapshot { border: 1px solid #46515f; border-radius: 10px; background: #1d232b; }"
        )

        layout = QVBoxLayout(self)
        layout.setContentsMargins(14, 12, 14, 12)
        layout.setSpacing(4)

        heading = label("FİLM BAĞLAMI")
        heading.setStyleSheet("font-weight:700; color:#f6c85f; letter-spacing:1px; border:none;")
        layout.addWidget(heading)

        layout.addWidget(self._caption("Önceki"))
        self.previous_label = label("—")
        self.previous_label.setStyleSheet("color:#8190a0; font-size:13px; border:none;")
        layout.addWidget(self.previous_label)

        layout.addWidget(self._caption("Geçen cümle"))
        self.current_label = label("")
        self.current_label.setTextFormat(Qt.TextFormat.RichText)
        self.current_label.setStyleSheet("font-size:17px; font-weight:600; border:none;")
        layout.addWidget(self.current_label)

        layout.addWidget(self._caption("Sonraki"))
        self.next_label = label("—")
        self.next_label.setStyleSheet("color:#8190a0; font-size:13px; border:none;")
        layout.addWidget(self.next_label)

    @staticmethod
    def _caption(text):
        caption = label(text)
        caption.setStyleSheet(
            "color:#6b7684; font-size:11px; font-weight:700; letter-spacing:1px; border:none;"
        )
        return caption

    def set_snapshot(self, previous_text, current_text, next_text, match_start, match_end):
        self.previous_label.setText(previous_text or "—")
        self.current_label.setText(highlight_span(current_text or "", match_start, match_end))
        self.next_label.setText(next_text or "—")


class LearningCardView(QWidget):
    """Rich, read-first presentation of one vocabulary card: term, category
    badge, meaning, explanation, one leading example, and the shared
    WordFamily/RelatedUsages sections.

    Unlike `Card` (used by Hızlı tekrar / Vocabulary Lab's flashcard-reveal
    flow), everything here is shown immediately — Study Mode is a reading
    surface, not a recall quiz, so there is no hide/reveal step.
    """

    def __init__(self):
        super().__init__()
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(14)

        header = QHBoxLayout()
        self.term_label = label("")
        self.term_label.setStyleSheet("font-size:32px; font-weight:800; color:#f6c85f; border:none;")
        header.addWidget(self.term_label, 1)
        self.badge_label = label("")
        self.badge_label.setStyleSheet("color:#c0c7d0; font-weight:600; letter-spacing:1px; border:none;")
        header.addWidget(self.badge_label)
        layout.addLayout(header)

        self.meaning_label = label("")
        self.meaning_label.setStyleSheet("font-size:19px; font-weight:600; border:none;")
        layout.addWidget(self.meaning_label)

        self.explanation_label = label("")
        self.explanation_label.setStyleSheet("color:#dfe3e8; border:none;")
        layout.addWidget(self.explanation_label)

        self.example_box = QFrame()
        self.example_box.setStyleSheet(
            "QFrame { border: none; border-left: 3px solid #f6c85f; padding-left: 12px; }"
        )
        example_layout = QVBoxLayout(self.example_box)
        example_layout.setContentsMargins(0, 4, 0, 4)
        example_layout.setSpacing(4)

        example_heading = label("ANA ÖRNEK")
        example_heading.setStyleSheet("font-weight:700; color:#f6c85f; letter-spacing:1px; border:none;")
        example_layout.addWidget(example_heading)

        self.example_label = label("")
        self.example_label.setStyleSheet("font-size:17px; border:none;")
        example_layout.addWidget(self.example_label)

        self.translation_label = label("")
        self.translation_label.setStyleSheet("color:#8190a0; border:none;")
        example_layout.addWidget(self.translation_label)

        layout.addWidget(self.example_box)

        self.family_section = WordFamilySection()
        layout.addWidget(self.family_section)

        self.usages_section = RelatedUsagesSection()
        layout.addWidget(self.usages_section)

        self.update_word(None)

    def update_word(self, word):
        if word is None:
            self.term_label.setText("Henüz bir eşleşme yok.")
            self.badge_label.setText("")
            self.meaning_label.setText("")
            self.explanation_label.setVisible(False)
            self.example_box.setVisible(False)
            self.family_section.set_word_family({}, "")
            self.usages_section.set_related_usages([])
            return

        self.term_label.setText(word.term.upper())
        badge_parts = [
            part for part in (word.category, "phrase" if word.is_phrase else "") if part
        ]
        self.badge_label.setText(" • ".join(badge_parts))

        self.meaning_label.setText(word.meaning or "Türkçe anlam henüz eklenmedi.")

        self.explanation_label.setText(word.explanation)
        self.explanation_label.setVisible(bool(word.explanation.strip()))

        has_example = bool(word.example.strip())
        self.example_box.setVisible(has_example)
        if has_example:
            self.example_label.setText(word.example)
            self.translation_label.setText(word.translation)
            self.translation_label.setVisible(bool(word.translation.strip()))

        self.family_section.set_word_family(word.word_family, word.term)
        self.usages_section.set_related_usages(word.related_usages)
