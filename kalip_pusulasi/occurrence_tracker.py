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
            (active[word.id], text, start, end, queued_at)
            for word, text, start, end, queued_at in self.pending
            if word.id in active
        ]
        self.pending.clear()
        self.pending.extend(retained)

    def _enqueue(self, inserted, words, now):
        self.reconcile(words)

        for word, sentence, start, end in inserted:
            if word.known:
                continue

            first_ten = {
                queued_word.id
                for queued_word, *_ in islice(self.pending, 10)
            }
            if word.id not in first_ten:
                self.pending.append((word, sentence, start, end, now))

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

    def _evict_stale(self, active_ids):
        while (
            self.pending
            and self.pending[0][0].id not in active_ids
        ):
            self.pending.popleft()

    def pop(self, now, active_ids):
        self._evict_stale(active_ids)

        if not self.pending or now - self.last_shown < self.dwell:
            return None

        word, sentence, start, end, _ = self.pending.popleft()
        self.last_shown = now
        return word, sentence, start, end

    def pop_immediate(self, now, active_ids):
        """Pop the next pending item on demand, bypassing the dwell wait.

        Used only by explicit user navigation (Study Mode's "Next Hit");
        the automatic tick-driven reveal path is unaffected and still goes
        through pop(), so its dwell timing is unchanged.
        """
        self._evict_stale(active_ids)

        if not self.pending:
            return None

        word, sentence, start, end, _ = self.pending.popleft()
        self.last_shown = now
        return word, sentence, start, end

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
