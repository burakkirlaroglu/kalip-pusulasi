"""Local SQLite persistence; never stores captured text or images."""
from __future__ import annotations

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
