"""Dependency-free matching, subtitle parsing, and recall scheduling."""
from __future__ import annotations

import html
import math
import random
import re
import unicodedata
from collections import deque
from dataclasses import dataclass, field


def normalize(text: str) -> str:
    text = unicodedata.normalize("NFKC", text).lower().replace("’", "'").replace("‘", "'")
    return re.sub(r"\s+", " ", re.sub(r"[^a-z0-9']", " ", text)).strip()


@dataclass
class Word:
    term: str
    meaning: str = ""
    explanation: str = ""
    example: str = ""
    translation: str = ""
    aliases: list[str] = field(default_factory=list)
    known: bool = False
    id: int = 0

    @classmethod
    def from_dict(cls, data: dict) -> Word:
        if not isinstance(data, dict):
            raise ValueError("Her kart bir JSON nesnesi olmalı.")
        term = data.get("term", "")
        if not isinstance(term, str) or not normalize(term) or len(term) > 200:
            raise ValueError("Kalıp 1–200 karakterlik İngilizce bir metin olmalı.")
        fields = {}
        for key in ("meaning", "explanation", "example", "translation"):
            value = data.get(key, "")
            if not isinstance(value, str) or len(value) > 4000:
                raise ValueError(f"{term}: {key} metin olmalı (en fazla 4000 karakter).")
            fields[key] = value.strip()
        aliases = data.get("aliases", [])
        if not isinstance(aliases, list) or len(aliases) > 40 or any(
            not isinstance(a, str) or not normalize(a) or len(a) > 200 for a in aliases
        ):
            raise ValueError(f"{term}: alternatif yazımlar geçersiz.")
        return cls(term=term.strip(), aliases=aliases, known=bool(data.get("known", False)), **fields)


def match_words(text: str, words: list[Word]) -> list[Word]:
    haystack = " " + normalize(text) + " "
    matches = [w for w in words if not w.known and any(
        " " + normalize(alias) + " " in haystack for alias in [w.term, *w.aliases]
    )]
    return sorted(matches, key=lambda w: len(w.term), reverse=True)


@dataclass(frozen=True)
class Cue:
    start: float
    end: float
    text: str


def parse_time(value: str) -> float:
    match = re.fullmatch(r"(?:(\d+):)?(\d{1,2}):(\d{2})(?:[.,](\d{1,3}))?", value.strip())
    if not match:
        raise ValueError("Süreyi 00:12:34 veya 12:34 biçiminde yaz.")
    hours, minutes, seconds, milliseconds = match.groups()
    if int(seconds) >= 60 or (hours is not None and int(minutes) >= 60):
        raise ValueError("Dakika ve saniye alanları 00–59 arasında olmalı.")
    return int(hours or 0) * 3600 + int(minutes) * 60 + int(seconds) + float("0." + (milliseconds or "0"))


def format_time(seconds: float) -> str:
    value = max(0, math.floor(seconds))
    return f"{value // 3600:02}:{value // 60 % 60:02}:{value % 60:02}"


def parse_subtitles(text: str) -> list[Cue]:
    cues = []
    for block in re.split(r"\n\s*\n", text.lstrip("\ufeff").replace("\r", "")):
        lines = block.splitlines()
        index = next((i for i, line in enumerate(lines) if "-->" in line), None)
        if index is None:
            continue
        try:
            left, right = lines[index].split("-->", 1)
            start = parse_time(left)
            end = parse_time(right.strip().split()[0])
        except (ValueError, IndexError):
            continue
        content = html.unescape(re.sub(r"<[^>]+>|\{[^}]+\}", "", " ".join(lines[index + 1:])))
        if end > start and content.strip():
            cues.append(Cue(start, end, content.strip()))
    return sorted(cues, key=lambda cue: (cue.start, cue.end))


class MatchQueue:
    """Kalıpları cümledeki sırayla gösterir; bekleyen kartları silmez."""

    def __init__(self, cooldown=None, dwell=12, ttl=None):
        # cooldown ve ttl eski çağrılarla uyumluluk için tutuluyor.
        self.dwell = dwell
        self.reset()

    def reset(self):
        self.last_text = ""
        self.pending = deque()
        self.last_shown = -math.inf

    def feed(self, text, words, now):
        normalized = normalize(text)

        # Aynı altyazının tekrar tekrar okunması kuyruğu çoğaltmasın.
        if normalized == self.last_text:
            return

        self.last_text = normalized

        if not normalized:
            return

        haystack = " " + normalized + " "
        matches = match_words(text, words)

        def position(word):
            positions = []

            for phrase in [word.term, *word.aliases]:
                phrase = normalize(phrase)
                if not phrase:
                    continue

                index = haystack.find(" " + phrase + " ")
                if index >= 0:
                    positions.append(index)

            # Aynı yerde başlayan kalıplarda uzun olan önce gelsin.
            return (
                min(positions) if positions else math.inf,
                -len(word.term),
            )

        for word in sorted(matches, key=position):
            # Her karta, geçtiği cümleyi de birlikte bağla.
            self.pending.append((word, text, now))

    def pop(self, now, active_ids):
        # Sonradan silinen veya "Biliyorum" yapılan kartları atla.
        while self.pending and self.pending[0][0].id not in active_ids:
            self.pending.popleft()

        if not self.pending:
            return None

        if now - self.last_shown < self.dwell:
            return None

        word, sentence, _ = self.pending.popleft()
        self.last_shown = now

        return word, sentence


class RecallDeck:
    def __init__(self):
        self.queue: list[int] = []
        self.previous: int | None = None

    def next(self, words: list[Word]) -> Word | None:
        active = {w.id: w for w in words if not w.known}
        self.queue = [key for key in self.queue if key in active]
        if not active:
            return None
        if not self.queue:
            self.queue = list(active)
            random.shuffle(self.queue)
            if len(self.queue) > 1 and self.queue[0] == self.previous:
                self.queue.append(self.queue.pop(0))
        self.previous = self.queue.pop(0)
        return active[self.previous]

    def again(self, word_id: int) -> None:
        self.queue = [key for key in self.queue if key != word_id]
        self.queue.insert(min(2, len(self.queue)), word_id)


def parse_bulk(text: str) -> list[Word]:
    result = []
    for number, line in enumerate(text.splitlines(), 1):
        if not line.strip():
            continue
        parts = [part.strip() for part in line.split("|")]
        if len(parts) > 6:
            raise ValueError(f"{number}. satırda fazla | ayırıcı var.")
        data = dict(zip(("term", "meaning", "explanation", "example", "translation"), parts))
        if len(parts) == 6:
            data["aliases"] = [a.strip() for a in parts[5].split(";") if a.strip()]
        result.append(Word.from_dict(data))
    if len(result) > 5000:
        raise ValueError("Tek seferde en fazla 5000 kart ekleyebilirsin.")
    return result
