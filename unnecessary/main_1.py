"""Mevcut main.py ile aynı klasöre kaydet ve bu dosyayı çalıştır."""
import html
import re
import sys

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QLabel, QScrollArea

from kalip_pusulasi import app


# Önceki sürümün renklerini güncelle.
COLORS = {
    "#111b17": "#171c22",
    "#eaf1e6": "#f3f4f6",
    "#b0c2b0": "#c0c7d0",
    "#1b2921": "#222a33",
    "#35473a": "#46515f",
    "#293b2d": "#303b48",
    "#49604b": "#566577",
    "#c7ee9d": "#f6c85f",
    "#c5ed9b": "#f6c85f",
    "#1d301a": "#171c22",
    "#17251c": "#222a33",
    "#597541": "#68552b",
    "#26382a": "#303b48",
    "#1c301a": "#171c22",
    "#19291e": "#222a33",
    "#334936": "#46515f",
    "#293c2c": "#303b48",
    "#344f34": "#46515f",
    "#d6ecbe": "#222a33",
    "#20371a": "#f3f4f6",
    "#eef8e6": "#303b48",
    "#a0bb8c": "#566577",
}

for old, new in COLORS.items():
    app.STYLE = app.STYLE.replace(old, new)

app.STYLE += """
QFrame#card QLabel#term {
    color: #f6c85f;
}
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
"""


def highlighted_subtitle(text, words=None):
    if words is None:
        words = []
    elif hasattr(words, "term"):
        words = [words]

    spans = []
    cleaned = text.replace("’", "'").replace("‘", "'")

    for word in words:
        if re.match(
            r"^(?:at|to|for|by|with)\s*\+",
            word.term.strip(),
            re.I,
        ):
            continue

        for phrase in [word.term, *word.aliases]:
            phrase = phrase.replace("’", "'").replace("‘", "'").strip()
            if not phrase:
                continue

            pattern = r"\s+".join(
                re.escape(token) for token in phrase.split()
            )

            for match in re.finditer(
                r"(?<!\w)" + pattern + r"(?!\w)",
                cleaned,
                re.I,
            ):
                spans.append(match.span())

    merged = []

    for start, end in sorted(spans):
        if merged and start <= merged[-1][1]:
            merged[-1] = (
                merged[-1][0],
                max(merged[-1][1], end),
            )
        else:
            merged.append((start, end))

    parts = []
    cursor = 0

    for start, end in merged:
        parts.append(html.escape(text[cursor:start]))
        parts.append(
            '<span style="color:#f6c85f; font-weight:700;">'
            + html.escape(text[start:end])
            + "</span>"
        )
        cursor = end

    parts.append(html.escape(text[cursor:]))
    return "".join(parts).replace("\n", "<br>")


def subtitle_panel():
    text = QLabel()
    text.setObjectName("liveSubtitle")
    text.setTextFormat(Qt.TextFormat.RichText)
    text.setWordWrap(True)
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


class ReadingWindow(app.MainWindow):
    def __init__(self, store):
        self.live_text = ""
        super().__init__(store)

        area, self.floating_subtitle = subtitle_panel()
        self.floating.layout().insertWidget(0, area)
        self.floating.resize(480, 650)
        self.render_subtitle()

    def build_ui(self):
        super().build_ui()

        area, self.large_subtitle = subtitle_panel()
        # Başlığın ve günlük sayacın hemen altına yerleştir.
        self.centralWidget().layout().insertWidget(2, area)

        # Önceki küçük "Okunan metin" alanına artık gerek yok.
        self.read_text.hide()

    def render_subtitle(self):
        content = (
            highlighted_subtitle(self.live_text, self.words)
            if self.live_text.strip()
            else "İngilizce altyazı burada görünecek."
        )

        for name in ("large_subtitle", "floating_subtitle"):
            widget = getattr(self, name, None)
            if widget is not None:
                widget.setText(content)

    def work_completed(self, token, operation, result, error):
        accepted = (
            not self.closing
            and token == self.token
            and operation == "capture"
            and not error
            and self.source == "capture"
        )

        super().work_completed(token, operation, result, error)

        if accepted and self.source == "capture":
            self.live_text = result[0]
            self.render_subtitle()

    def tick(self):
        super().tick()

        if self.source == "srt" and self.srt_playing:
            position = self.position()
            text = " ".join(
                cue.text
                for cue in self.cues
                if cue.start <= position < cue.end
            )
            if text != self.live_text:
                self.live_text = text
                self.render_subtitle()

    def refresh_words(self):
        super().refresh_words()
        self.render_subtitle()

    def stop_capture(self):
        was_capturing = self.source == "capture"
        super().stop_capture()

        if was_capturing:
            self.live_text = ""
            self.render_subtitle()

    def tab_changed(self, index):
        super().tab_changed(index)
        self.live_text = ""
        self.render_subtitle()


# Mevcut uygulamanın başlangıcını, yeni pencere sınıfıyla kullan.
app.MainWindow = ReadingWindow

if __name__ == "__main__":
    sys.exit(app.run())