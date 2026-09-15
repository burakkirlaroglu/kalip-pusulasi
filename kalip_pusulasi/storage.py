"""Local SQLite storage for cards and subtitle contexts; no images."""
from __future__ import annotations

import hashlib
import uuid
from .core import find_matches

import json
import os
import sqlite3
import sys
from dataclasses import asdict
from datetime import date
from pathlib import Path

from .core import Word, normalize


def data_directory() -> Path:
    if sys.platform == "darwin":
        return Path.home() / "Library" / "Application Support" / "KalipPusulasi"
    return Path(os.environ.get("XDG_DATA_HOME", Path.home() / ".local" / "share")) / "KalipPusulasi"


class Store:
    def __init__(self, path: Path | None = None):
        self.path = path if path is not None else data_directory() / "words.sqlite3"
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.db = sqlite3.connect(self.path, timeout=5)
        self.db.execute("PRAGMA foreign_keys=ON")
        self.db.executescript("""
            CREATE TABLE IF NOT EXISTS words (
                id INTEGER PRIMARY KEY, normalized TEXT NOT NULL UNIQUE,
                term TEXT NOT NULL, meaning TEXT NOT NULL DEFAULT '',
                explanation TEXT NOT NULL DEFAULT '', example TEXT NOT NULL DEFAULT '',
                translation TEXT NOT NULL DEFAULT '', aliases TEXT NOT NULL DEFAULT '[]',
                known INTEGER NOT NULL DEFAULT 0
            );
            CREATE TABLE IF NOT EXISTS seen (
                day TEXT NOT NULL, word_id INTEGER NOT NULL REFERENCES words(id) ON DELETE CASCADE,
                PRIMARY KEY (day, word_id)
            );
            CREATE TABLE IF NOT EXISTS metadata (key TEXT PRIMARY KEY, value TEXT);
        """)
        if not self.db.execute("SELECT 1 FROM metadata WHERE key='seeded'").fetchone():
            initial = json.loads(Path(__file__).with_name("starter_words.json").read_text(encoding="utf-8"))
            with self.db:
                self._upsert([Word.from_dict(item) for item in initial], merge=False)
                self.db.execute("INSERT INTO metadata VALUES ('seeded', '1')")

        self._create_occurrence_schema()

    def words(self) -> list[Word]:
        rows = self.db.execute("SELECT id,term,meaning,explanation,example,translation,aliases,known FROM words ORDER BY id")
        return [Word(id=r[0], term=r[1], meaning=r[2], explanation=r[3], example=r[4],
                     translation=r[5], aliases=json.loads(r[6]), known=bool(r[7])) for r in rows]

    def _upsert(self, words: list[Word], merge: bool) -> None:
        for word in words:
            old = self.db.execute("SELECT meaning,explanation,example,translation,aliases,known FROM words WHERE normalized=?",
                                  (normalize(word.term),)).fetchone()
            fields = [word.meaning, word.explanation, word.example, word.translation, json.dumps(word.aliases, ensure_ascii=False)]
            known = int(word.known)
            if old and merge:
                fields = [new if new and new != '[]' else prior for new, prior in zip(fields, old[:5])]
                known = old[5]
            self.db.execute("""
                INSERT INTO words(normalized,term,meaning,explanation,example,translation,aliases,known)
                VALUES (?,?,?,?,?,?,?,?) ON CONFLICT(normalized) DO UPDATE SET
                term=excluded.term, meaning=excluded.meaning, explanation=excluded.explanation,
                example=excluded.example, translation=excluded.translation, aliases=excluded.aliases,
                known=excluded.known
            """, (normalize(word.term), word.term, *fields, known))

    def upsert(self, words: list[Word], merge: bool = True) -> None:
        # Validate the whole batch before writing anything.
        validated = [Word.from_dict(asdict(word)) for word in words]
        with self.db:
            self._upsert(validated, merge)

    def set_known(self, word_id: int, known: bool) -> None:
        with self.db:
            self.db.execute("UPDATE words SET known=? WHERE id=?", (int(known), word_id))

    def delete(self, word_id: int) -> None:
        with self.db:
            self.db.execute("DELETE FROM words WHERE id=?", (word_id,))

    def mark_seen(self, word_id: int) -> None:
        with self.db:
            self.db.execute("INSERT OR IGNORE INTO seen VALUES (?,?)", (date.today().isoformat(), word_id))

    def today_count(self) -> int:
        return self.db.execute("SELECT COUNT(*) FROM seen WHERE day=?", (date.today().isoformat(),)).fetchone()[0]

    def export_json(self, path: Path) -> None:
        payload = {"version": 1, "words": [asdict(word) for word in self.words()]}
        # Atomic replace prevents a partial backup if the write fails.
        import tempfile
        temporary = None
        try:
            with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=path.parent, delete=False) as handle:
                temporary = Path(handle.name)
                json.dump(payload, handle, ensure_ascii=False, indent=2)
                handle.flush()
                os.fsync(handle.fileno())
            temporary.replace(path)
        finally:
            if temporary and temporary.exists():
                temporary.unlink()

    def import_json(self, path: Path) -> int:
        if path.stat().st_size > 10_000_000:
            raise ValueError("Yedek dosyası 10 MB'den küçük olmalı.")
        payload = json.loads(path.read_text(encoding="utf-8-sig"))
        items = payload.get("words") if isinstance(payload, dict) else payload
        if not isinstance(items, list) or len(items) > 5000:
            raise ValueError("Yedekte en fazla 5000 kart içeren bir words listesi olmalı.")
        words = [Word.from_dict(item) for item in items]
        self.upsert(words, merge=False)
        return len(words)

    def close(self) -> None:
        self.db.close()

    def _create_occurrence_schema(self):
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

    def _record_occurrences(self, source_id, index, words):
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

    @staticmethod
    def _dict_rows(cursor):
        names = [column[0] for column in cursor.description]
        return [
            dict(zip(names, row))
            for row in cursor.fetchall()
        ]

    def count_occurrences(self, card_id, source_id=None):
        sql = "SELECT COUNT(*) FROM card_occurrence WHERE card_id=?"
        params = [card_id]

        if source_id is not None:
            sql += " AND source_id=?"
            params.append(source_id)

        return self.db.execute(sql, params).fetchone()[0]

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
