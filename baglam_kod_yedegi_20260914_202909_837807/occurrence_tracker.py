"""Offline eşleştirme, altyazı bağlamı kaydı ve gösterim kuyruğu."""
from __future__ import annotations

import hashlib
import json
import math
import re
import uuid

from collections import deque
from dataclasses import dataclass
from itertools import islice


def clean(text):
    # Karakter sayısı değişmez: konumlar orijinal metne aittir.
    return text.replace("’", "'").replace("‘", "'")


def text_key(text):
    return re.sub(r"\s+", " ", clean(text)).strip()


@dataclass(frozen=True)
class Match:
    word: object
    start: int
    end: int


def find_matches(text, words):
    """Uzun kalıp öncelikli, çakışmasız bütün kullanım yerleri."""
    prepared = clean(text)
    candidates = []
    seen = set()

    for word in words:
        # Eski semantic kartları literal matcher'a sokma.
        if re.match(
            r"^(?:at|to|for|by|with)\s*\+",
            word.term.strip(),
            re.I,
        ):
            continue

        for phrase in [word.term, *(word.aliases or [])]:
            phrase = clean(phrase).strip()
            if not phrase:
                continue

            pattern = r"\s+".join(
                re.escape(token) for token in phrase.split()
            )

            for found in re.finditer(
                r"(?<!\w)" + pattern + r"(?!\w)",
                prepared,
                re.I,
            ):
                key = (word.id, found.start(), found.end())
                if key in seen:
                    continue
                seen.add(key)
                candidates.append(
                    Match(word, found.start(), found.end())
                )

    chosen = []

    for match in sorted(
        candidates,
        key=lambda item: (
            -(item.end - item.start),
            item.start,
            item.word.id,
        ),
    ):
        if any(
            match.start < old.end and old.start < match.end
            for old in chosen
        ):
            continue
        chosen.append(match)

    # Biliyorum filtresi burada uygulanmaz.
    # Bu kartların occurrence'ları da saklanır.
    return sorted(
        chosen,
        key=lambda item: (item.start, item.end, item.word.id),
    )


class OccurrenceTracker:
    """
    Store'un mevcut SQLite bağlantısını kullanır.
    GUI/main thread içinde çalıştırılır.

    pending biçimi mevcut üç kart önizlemesiyle uyumludur:
        (Word, current_text, queued_at)
    """

    def __init__(self, store, dwell=12):
        self.store = store
        self.db = store.db
        self.dwell = dwell
        self.pending = deque()
        self.last_shown = -math.inf
        self._live_source = None
        self._live_index = -1
        self._live_key = None
        self._create_schema()

    def _create_schema(self):
        self.db.executescript("""
            CREATE TABLE IF NOT EXISTS subtitle_source (
                id INTEGER PRIMARY KEY,
                source_key TEXT NOT NULL UNIQUE,
                name TEXT NOT NULL,
                kind TEXT NOT NULL CHECK(kind IN ('srt', 'live')),
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            );

            CREATE TABLE IF NOT EXISTS subtitle_segment (
                source_id INTEGER NOT NULL
                    REFERENCES subtitle_source(id) ON DELETE CASCADE,
                subtitle_index INTEGER NOT NULL,
                text TEXT NOT NULL,
                start_seconds REAL,
                end_seconds REAL,
                PRIMARY KEY(source_id, subtitle_index)
            );

            CREATE TABLE IF NOT EXISTS card_occurrence (
                id INTEGER PRIMARY KEY,
                card_id INTEGER NOT NULL
                    REFERENCES words(id) ON DELETE CASCADE,
                source_id INTEGER NOT NULL,
                subtitle_index INTEGER NOT NULL,
                matched_text TEXT NOT NULL,
                match_start INTEGER NOT NULL,
                match_end INTEGER NOT NULL,
                previous_text TEXT,
                current_text TEXT NOT NULL,
                next_text TEXT,
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,

                FOREIGN KEY(source_id, subtitle_index)
                    REFERENCES subtitle_segment(
                        source_id, subtitle_index
                    ) ON DELETE CASCADE,

                CHECK(match_start >= 0),
                CHECK(match_end > match_start),

                UNIQUE(
                    source_id, subtitle_index,
                    card_id, match_start, match_end
                )
            );

            CREATE INDEX IF NOT EXISTS occurrence_card_source
            ON card_occurrence(
                card_id, source_id, subtitle_index, match_start
            );
        """)

    def register_subtitles(self, name, cues, source_key=None):
        cues = list(cues)
        payload = [
            [cue.start, cue.end, cue.text]
            for cue in cues
        ]
        digest = hashlib.sha256(
            json.dumps(
                payload,
                ensure_ascii=False,
                separators=(",", ":"),
            ).encode("utf-8")
        ).hexdigest()

        key = f"srt:{source_key or name}:{digest}"

        with self.db:
            self.db.execute(
                """
                INSERT INTO subtitle_source(source_key, name, kind)
                VALUES (?, ?, 'srt')
                ON CONFLICT(source_key) DO NOTHING
                """,
                (key, name),
            )
            source_id = self.db.execute(
                "SELECT id FROM subtitle_source WHERE source_key=?",
                (key,),
            ).fetchone()[0]

            self.db.executemany(
                """
                INSERT INTO subtitle_segment(
                    source_id, subtitle_index, text,
                    start_seconds, end_seconds
                )
                VALUES (?, ?, ?, ?, ?)
                ON CONFLICT(source_id, subtitle_index) DO NOTHING
                """,
                [
                    (
                        source_id,
                        index,
                        cue.text,
                        cue.start,
                        cue.end,
                    )
                    for index, cue in enumerate(cues)
                ],
            )

        return source_id

    def start_live_source(self, name="Canlı film oturumu"):
        with self.db:
            cursor = self.db.execute(
                """
                INSERT INTO subtitle_source(source_key, name, kind)
                VALUES (?, ?, 'live')
                """,
                (f"live:{uuid.uuid4().hex}", name),
            )
            source_id = cursor.lastrowid

        self._live_source = source_id
        self._live_index = -1
        self._live_key = None
        return source_id

    def end_live_source(self):
        self._live_source = None
        self._live_index = -1
        self._live_key = None

    def _record(self, source_id, index, words):
        row = self.db.execute(
            """
            SELECT current.text, previous.text, following.text
            FROM subtitle_segment AS current
            LEFT JOIN subtitle_segment AS previous
              ON previous.source_id=current.source_id
             AND previous.subtitle_index=current.subtitle_index-1
            LEFT JOIN subtitle_segment AS following
              ON following.source_id=current.source_id
             AND following.subtitle_index=current.subtitle_index+1
            WHERE current.source_id=? AND current.subtitle_index=?
            """,
            (source_id, index),
        ).fetchone()

        if row is None:
            raise ValueError("Altyazı satırı bulunamadı.")

        current, previous, following = row
        inserted = []

        for match in find_matches(current, words):
            cursor = self.db.execute(
                """
                INSERT INTO card_occurrence(
                    card_id, source_id, subtitle_index,
                    matched_text, match_start, match_end,
                    previous_text, current_text, next_text
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(
                    source_id, subtitle_index,
                    card_id, match_start, match_end
                ) DO NOTHING
                """,
                (
                    match.word.id,
                    source_id,
                    index,
                    current[match.start:match.end],
                    match.start,
                    match.end,
                    previous,
                    current,
                    following,
                ),
            )

            if cursor.rowcount == 1:
                inserted.append((match.word, current))

        return inserted

    def reconcile(self, words):
        """Kart değişikliklerinde bütün kuyruğu sıfırlama."""
        active = {
            word.id: word
            for word in words
            if not word.known
        }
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

        # Kaydetme başarısız olursa queue'ya hiçbir şey eklenmez.
        with self.db:
            inserted = self._record(source_id, index, words)

        self._enqueue(inserted, words, now)
        return len(inserted)

    def feed(self, text, words, now):
        """OCR girişi. Sonraki farklı metin previous.next_text'i tamamlar."""
        key = text_key(text)

        if not key:
            # Boş ekran sonrasında aynı metin yeniden gelirse
            # ayrı bir gözlem olarak ele al.
            self._live_key = None
            return 0

        if key == self._live_key:
            return 0

        if self._live_source is None:
            self.start_live_source()

        words = list(words)
        source_id = self._live_source
        index = self._live_index + 1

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

            inserted = self._record(source_id, index, words)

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

        if not self.pending:
            return None

        if now - self.last_shown < self.dwell:
            return None

        word, sentence, _ = self.pending.popleft()
        self.last_shown = now
        return word, sentence

    def reset(self):
        """Yalnızca gösterim kuyruğunu temizler; kayıtları silmez."""
        self.pending.clear()
        self.last_shown = -math.inf

    def count_occurrences(self, card_id, source_id=None):
        sql = "SELECT COUNT(*) FROM card_occurrence WHERE card_id=?"
        params = [card_id]

        if source_id is not None:
            sql += " AND source_id=?"
            params.append(source_id)

        return self.db.execute(sql, params).fetchone()[0]

    @staticmethod
    def _dict_rows(cursor):
        names = [column[0] for column in cursor.description]
        return [
            dict(zip(names, row))
            for row in cursor.fetchall()
        ]

    def list_occurrences(
        self, card_id, source_id=None, limit=50, offset=0
    ):
        sql = """
            SELECT occurrence.*, source.name AS source_name
            FROM card_occurrence AS occurrence
            JOIN subtitle_source AS source
              ON source.id=occurrence.source_id
            WHERE occurrence.card_id=?
        """
        params = [card_id]

        if source_id is not None:
            sql += " AND occurrence.source_id=?"
            params.append(source_id)

        sql += """
            ORDER BY occurrence.source_id,
                     occurrence.subtitle_index,
                     occurrence.match_start
            LIMIT ? OFFSET ?
        """
        params.extend([
            max(1, min(int(limit), 500)),
            max(0, int(offset)),
        ])
        return self._dict_rows(self.db.execute(sql, params))

    def get_occurrence(self, occurrence_id):
        rows = self._dict_rows(
            self.db.execute(
                "SELECT * FROM card_occurrence WHERE id=?",
                (occurrence_id,),
            )
        )
        return rows[0] if rows else None