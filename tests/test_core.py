import json
import tempfile
import unittest
from pathlib import Path

from kalip_pusulasi.core import Cue, MatchQueue, RecallDeck, Word, match_words, parse_bulk, parse_subtitles, parse_time
from kalip_pusulasi.occurrence_tracker import OccurrenceTracker
from kalip_pusulasi.storage import Store


class CoreTests(unittest.TestCase):
    def test_boundaries_and_variants(self):
        words = [Word('bow', id=1), Word('get his hands on', aliases=['got my hands on'], id=2)]
        self.assertEqual(match_words('a rainbow', words), [])
        self.assertEqual(match_words('I got my hands on it!', words), [words[1]])
        words[1].known = True
        self.assertEqual(match_words('I got my hands on it!', words), [])

    def test_category_and_is_phrase_validation(self):
        word = Word.from_dict({'term': 'succeed', 'category': 'verb', 'is_phrase': False})
        self.assertEqual(word.category, 'verb')
        self.assertFalse(word.is_phrase)

        word = Word.from_dict({'term': 'give up', 'is_phrase': True})
        self.assertEqual(word.category, '')
        self.assertTrue(word.is_phrase)

        with self.assertRaises(ValueError):
            Word.from_dict({'term': 'x', 'category': 'Preposition'})

    def test_word_family_validation(self):
        word = Word.from_dict({
            'term': 'succeed',
            'word_family': {
                'verb': {'term': 'succeed', 'meaning': 'başarmak', 'example': 'I will succeed.', 'translation': 'Başaracağım.'},
                'noun': {'term': 'success'},
            },
        })
        self.assertEqual(word.word_family['verb']['term'], 'succeed')
        self.assertEqual(word.word_family['verb']['meaning'], 'başarmak')
        self.assertEqual(word.word_family['noun'], {'term': 'success', 'meaning': '', 'example': '', 'translation': ''})

    def test_word_family_defaults_to_empty(self):
        self.assertEqual(Word.from_dict({'term': 'plain'}).word_family, {})

    def test_word_family_rejects_invalid_role(self):
        with self.assertRaises(ValueError):
            Word.from_dict({'term': 'x', 'word_family': {'preposition': {'term': 'y'}}})

    def test_word_family_rejects_missing_member_term(self):
        with self.assertRaises(ValueError):
            Word.from_dict({'term': 'x', 'word_family': {'verb': {'meaning': 'no term here'}}})

    def test_word_family_rejects_unknown_member_field(self):
        with self.assertRaises(ValueError):
            Word.from_dict({'term': 'x', 'word_family': {'verb': {'term': 'x', 'bogus': 'y'}}})

    def test_word_family_rejects_non_dict_shapes(self):
        with self.assertRaises(ValueError):
            Word.from_dict({'term': 'x', 'word_family': []})
        with self.assertRaises(ValueError):
            Word.from_dict({'term': 'x', 'word_family': {'verb': 'succeed'}})

    def test_related_usages_validation(self):
        word = Word.from_dict({
            'term': 'used to',
            'related_usages': [
                {'title': 'Past habit', 'pattern': 'used to + V1', 'example': 'I used to work at night.'},
                {'title': 'Be accustomed to', 'pattern': 'be used to + V-ing'},
            ],
        })
        self.assertEqual(len(word.related_usages), 2)
        self.assertEqual(word.related_usages[0]['title'], 'Past habit')
        self.assertEqual(word.related_usages[0]['example'], 'I used to work at night.')
        self.assertEqual(word.related_usages[1]['meaning'], '')

    def test_related_usages_defaults_to_empty_list(self):
        self.assertEqual(Word.from_dict({'term': 'plain'}).related_usages, [])

    def test_related_usages_rejects_non_list(self):
        with self.assertRaises(ValueError):
            Word.from_dict({'term': 'x', 'related_usages': {'title': 'not a list'}})

    def test_related_usages_rejects_missing_title_or_pattern(self):
        with self.assertRaises(ValueError):
            Word.from_dict({'term': 'x', 'related_usages': [{'pattern': 'no title'}]})
        with self.assertRaises(ValueError):
            Word.from_dict({'term': 'x', 'related_usages': [{'title': 'no pattern'}]})

    def test_related_usages_rejects_unknown_field(self):
        with self.assertRaises(ValueError):
            Word.from_dict({
                'term': 'x',
                'related_usages': [{'title': 't', 'pattern': 'p', 'bogus': 'y'}],
            })

    def test_word_family_and_related_usages_reject_whole_card_atomically(self):
        # A malformed nested field must prevent the entire card from validating,
        # not just silently drop the bad piece.
        with self.assertRaises(ValueError):
            Word.from_dict({
                'term': 'succeed',
                'meaning': 'başarmak',
                'word_family': {'verb': {'term': 'succeed'}, 'noun': {}},
            })

    def test_multiple_punctuated_phrases(self):
        words = [Word('as well', id=1), Word('despite', id=2)]
        self.assertEqual({w.id for w in match_words('Despite the rain, I studied\nas well.', words)}, {1, 2})

    def test_time_and_subtitle_formats(self):
        self.assertAlmostEqual(parse_time('01:02:03,125'), 3723.125)
        self.assertEqual(parse_time('12:30'), 750)
        for bad in ('abc', '00:99:00', '00:00:70', '-1:23'):
            with self.assertRaises(ValueError):
                parse_time(bad)
        srt = '\ufeff1\r\n00:00:01,200 --> 00:00:03,000\r\n<b>Despite</b> rain.\r\n\r\n2\r\n00:00:02,000 --> 00:00:04,000\r\nAs well.'
        cues = parse_subtitles(srt)
        self.assertEqual(len(cues), 2)
        self.assertEqual(cues[0].text, 'Despite rain.')
        self.assertEqual(cues[0].start, 1.2)
        vtt = 'WEBVTT\n\n00:01.500 --> 00:04.000 align:start\nHello &amp; goodbye.'
        self.assertEqual(parse_subtitles(vtt)[0].text, 'Hello & goodbye.')
        self.assertEqual(parse_subtitles('1\n00:00:05,000 --> 00:00:02,000\nBad'), [])

    def test_match_queue_no_duplicates_or_stale_cards(self):
        a, b = Word('despite', id=1), Word('as well', id=2)
        queue = MatchQueue()
        queue.feed('despite', [a, b], 0)
        self.assertEqual(queue.pop(0, {1, 2})[0], a)
        queue.feed('despite', [a, b], 16)
        self.assertIsNone(queue.pop(16, {1, 2}))  # same paused subtitle
        queue.feed('as well', [a, b], 17)
        self.assertIsNone(queue.pop(30, {1, 2}))  # expired
        queue.reset()
        queue.feed('despite as well', [a, b], 31)
        self.assertEqual(queue.pop(31, {1, 2})[0], a)
        self.assertIsNone(queue.pop(33, {1, 2}))
        self.assertEqual(queue.pop(37, {1, 2})[0], b)
        queue.reset()
        queue.feed('despite', [a, b], 40)
        self.assertIsNone(queue.pop(40, {2}))  # marked known while queued

    def test_recall_handles_known_deleted_and_again(self):
        words = [Word(str(n), id=n) for n in range(1, 5)]
        deck = RecallDeck()
        first = deck.next(words)
        deck.again(first.id)
        self.assertIn(first.id, deck.queue)
        words = [word for word in words if word.id != first.id]
        for _ in range(30):
            self.assertNotEqual(deck.next(words).id, first.id)
        for word in words:
            word.known = True
        self.assertIsNone(deck.next(words))

    def test_bulk_validates_whole_batch(self):
        words = parse_bulk('figure out | çözmek | Bir şeyi anlamak. | I figured it out. | Çözdüm. | figured out; figures out')
        self.assertEqual(words[0].aliases, ['figured out', 'figures out'])
        with self.assertRaises(ValueError):
            parse_bulk('okay | tamam\n | empty')


class PersistenceTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.path = Path(self.temp.name) / 'words.sqlite3'
        self.store = Store(self.path)

    def tearDown(self):
        self.store.close()
        self.temp.cleanup()

    def test_seed_and_persistence(self):
        self.assertEqual(len(self.store.words()), 40)
        word = self.store.words()[0]
        self.store.set_known(word.id, True)
        self.store.mark_seen(word.id)
        self.store.mark_seen(word.id)
        self.assertEqual(self.store.today_count(), 1)
        self.store.close()
        self.store = Store(self.path)
        self.assertTrue(self.store.words()[0].known)
        self.assertEqual(self.store.today_count(), 1)

    def test_deleted_seeds_do_not_reappear(self):
        for word in self.store.words():
            self.store.delete(word.id)
        self.store.close()
        self.store = Store(self.path)
        self.assertEqual(self.store.words(), [])

    def test_merge_preserves_example(self):
        original = self.store.words()[0]
        self.store.upsert([Word(original.term, meaning='yeni anlam')])
        self.assertEqual(self.store.words()[0].meaning, 'yeni anlam')
        self.assertEqual(self.store.words()[0].example, original.example)

    def test_json_roundtrip_and_invalid_import_is_atomic(self):
        path = Path(self.temp.name) / 'backup.json'
        self.store.export_json(path)
        self.store.delete(self.store.words()[0].id)
        self.assertEqual(self.store.import_json(path), 40)
        self.assertEqual(len(self.store.words()), 40)
        path.write_text(json.dumps({'words': [{'term': 'valid new term'}, {'term': 123}]}))
        with self.assertRaises(ValueError):
            self.store.import_json(path)
        self.assertEqual(len(self.store.words()), 40)

    def test_category_and_is_phrase_persist_and_filter(self):
        word = self.store.words()[0]
        self.store.upsert([Word(word.term, category='verb', is_phrase=True)], merge=False)
        reloaded = next(w for w in self.store.words() if w.id == word.id)
        self.assertEqual(reloaded.category, 'verb')
        self.assertTrue(reloaded.is_phrase)
        self.assertTrue(all(w.category == 'verb' for w in self.store.words(category='verb')))
        self.assertIn(reloaded.id, {w.id for w in self.store.words(category='verb')})

    def test_merge_preserves_category_and_is_phrase(self):
        word = self.store.words()[0]
        self.store.upsert([Word(word.term, category='noun', is_phrase=True)], merge=False)
        self.store.upsert([Word(word.term, meaning='yeni anlam')])  # merge=True default
        reloaded = next(w for w in self.store.words() if w.id == word.id)
        self.assertEqual(reloaded.category, 'noun')
        self.assertTrue(reloaded.is_phrase)

    def test_word_family_and_related_usages_persist_and_roundtrip(self):
        word = self.store.words()[0]
        family = {
            'verb': {'term': 'succeed', 'meaning': 'başarmak', 'example': 'I will succeed.', 'translation': 'Başaracağım.'},
            'noun': {'term': 'success', 'meaning': 'başarı', 'example': '', 'translation': ''},
        }
        usages = [{'title': 'Past habit', 'pattern': 'used to + V1', 'meaning': '', 'example': '', 'translation': ''}]
        self.store.upsert([Word(word.term, word_family=family, related_usages=usages)], merge=False)
        reloaded = next(w for w in self.store.words() if w.id == word.id)
        self.assertEqual(reloaded.word_family, family)
        self.assertEqual(reloaded.related_usages, usages)

    def test_merge_preserves_word_family_and_related_usages_when_omitted(self):
        word = self.store.words()[0]
        family = {'verb': {'term': 'succeed', 'meaning': '', 'example': '', 'translation': ''}}
        usages = [{'title': 't', 'pattern': 'p', 'meaning': '', 'example': '', 'translation': ''}]
        self.store.upsert([Word(word.term, word_family=family, related_usages=usages)], merge=False)
        self.store.upsert([Word(word.term, meaning='yeni anlam')])  # merge=True default, omits both fields
        reloaded = next(w for w in self.store.words() if w.id == word.id)
        self.assertEqual(reloaded.word_family, family)
        self.assertEqual(reloaded.related_usages, usages)

    def test_export_import_roundtrip_preserves_word_family_and_related_usages(self):
        word = self.store.words()[0]
        family = {'adjective': {'term': 'successful', 'meaning': 'başarılı', 'example': '', 'translation': ''}}
        usages = [{'title': 't', 'pattern': 'p', 'meaning': 'm', 'example': 'e', 'translation': 'tr'}]
        self.store.upsert([Word(word.term, word_family=family, related_usages=usages)], merge=False)

        path = Path(self.temp.name) / 'family_backup.json'
        self.store.export_json(path)
        self.store.close()
        self.store = Store(self.path)
        self.assertEqual(self.store.import_json(path), 40)

        reloaded = next(w for w in self.store.words() if w.id == word.id)
        self.assertEqual(reloaded.word_family, family)
        self.assertEqual(reloaded.related_usages, usages)

    def test_existing_cards_without_new_fields_keep_working(self):
        # Cards created before word_family/related_usages existed must load with safe defaults.
        word = self.store.words()[0]
        self.assertEqual(word.word_family, {})
        self.assertEqual(word.related_usages, [])

    def test_migration_adds_columns_to_pre_existing_database(self):
        import sqlite3
        old_path = Path(self.temp.name) / 'legacy.sqlite3'
        connection = sqlite3.connect(old_path)
        connection.executescript('''
            CREATE TABLE words (
                id INTEGER PRIMARY KEY, normalized TEXT NOT NULL UNIQUE,
                term TEXT NOT NULL, meaning TEXT NOT NULL DEFAULT '',
                explanation TEXT NOT NULL DEFAULT '', example TEXT NOT NULL DEFAULT '',
                translation TEXT NOT NULL DEFAULT '', aliases TEXT NOT NULL DEFAULT '[]',
                known INTEGER NOT NULL DEFAULT 0
            );
            CREATE TABLE metadata (key TEXT PRIMARY KEY, value TEXT);
            INSERT INTO metadata VALUES ('seeded', '1');
            INSERT INTO words(normalized, term) VALUES ('legacy', 'legacy');
        ''')
        connection.commit()
        connection.close()

        migrated = Store(old_path)
        try:
            words = migrated.words()
            self.assertEqual(len(words), 1)
            self.assertEqual(words[0].category, '')
            self.assertFalse(words[0].is_phrase)
            self.assertEqual(words[0].word_family, {})
            self.assertEqual(words[0].related_usages, [])
        finally:
            migrated.close()

    def test_html_backup_compatibility(self):
        path = Path(self.temp.name) / 'html.json'
        path.write_text(json.dumps({'version': 1, 'words': [{'id':'s0','term':'despite','meaning':'rağmen','known':True}]}))
        self.store.import_json(path)
        self.assertTrue(self.store.words()[0].known)


class OccurrenceTrackerPopTests(unittest.TestCase):
    """Study Mode's manual "Next Hit" needs to bypass the dwell wait without
    changing pop()'s own existing dwell-gated behavior at all."""

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.store = Store(Path(self.temp.name) / 'words.sqlite3')
        self.tracker = OccurrenceTracker(self.store, dwell=12)
        self.words = [
            w for w in self.store.words()
            if w.term in ('despite', 'as well', 'give up')
        ]
        source_id = self.tracker.register_subtitles('Test film', [
            Cue(0.0, 1.0, 'Despite the rain.'),
            Cue(1.0, 2.0, 'I watch movies as well.'),
            Cue(2.0, 3.0, 'I will not give up.'),
        ])
        for index in range(3):
            self.tracker.process_subtitle(source_id, index, self.words, 0)

    def tearDown(self):
        self.store.close()
        self.temp.cleanup()

    def test_pop_still_respects_dwell_unchanged(self):
        active_ids = {w.id for w in self.words}
        first = self.tracker.pop(0, active_ids)
        self.assertIsNotNone(first)
        self.assertIsNone(self.tracker.pop(5, active_ids), 'dwell has not elapsed yet')
        self.assertIsNotNone(self.tracker.pop(12, active_ids), 'dwell elapsed')

    def test_pop_immediate_bypasses_dwell(self):
        active_ids = {w.id for w in self.words}
        first = self.tracker.pop(0, active_ids)
        self.assertIsNotNone(first)
        # A manual advance one second later must not need to wait for dwell.
        second = self.tracker.pop_immediate(1, active_ids)
        self.assertIsNotNone(second)
        self.assertNotEqual(first[0].id, second[0].id)

    def test_pop_immediate_resets_the_dwell_clock(self):
        active_ids = {w.id for w in self.words}
        self.tracker.pop_immediate(5, active_ids)
        self.assertIsNone(
            self.tracker.pop(6, active_ids),
            'the automatic path must wait out a fresh dwell window after a manual advance',
        )

    def test_pop_carries_the_exact_match_span_from_the_matcher(self):
        active_ids = {w.id for w in self.words}
        word, sentence, start, end = self.tracker.pop(0, active_ids)
        self.assertEqual(word.term, 'despite')
        self.assertEqual(sentence, 'Despite the rain.')
        self.assertEqual(sentence[start:end].casefold(), 'despite')


class OccurrenceTrackerMatchSpanTests(unittest.TestCase):
    """Duplicate occurrences and alias/inflection matches must each carry
    their own correct, distinguishable span through the real pipeline
    (matcher -> Store -> OccurrenceTracker), not a guessed/first-found one."""

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.store = Store(Path(self.temp.name) / 'words.sqlite3')
        self.tracker = OccurrenceTracker(self.store, dwell=12)

    def tearDown(self):
        self.store.close()
        self.temp.cleanup()

    def test_duplicate_occurrences_in_one_line_get_distinct_spans(self):
        self.store.upsert([Word(term='to', category='')], merge=False)
        words = self.store.words()
        source_id = self.tracker.register_subtitles('Test film', [
            Cue(0.0, 1.0, 'I went to the office to talk to my manager.'),
        ])
        self.tracker.process_subtitle(source_id, 0, words, 0)

        active_ids = {w.id for w in words}
        word, sentence, start, end = self.tracker.pop(0, active_ids)
        self.assertEqual(sentence[start:end], 'to')
        # The first "to" in the sentence is the one that actually got queued.
        self.assertEqual(start, sentence.index('to'))

    def test_alias_match_carries_the_actual_inflected_span_not_the_canonical_term(self):
        self.store.upsert([Word(
            term='succeed', category='verb',
            aliases=['succeeds', 'succeeded', 'succeeding'],
        )], merge=False)
        words = self.store.words()
        source_id = self.tracker.register_subtitles('Test film', [
            Cue(0.0, 1.0, 'She finally succeeded after several attempts.'),
        ])
        self.tracker.process_subtitle(source_id, 0, words, 0)

        active_ids = {w.id for w in words}
        word, sentence, start, end = self.tracker.pop(0, active_ids)
        self.assertEqual(word.term, 'succeed')  # canonical term on the card
        self.assertEqual(sentence[start:end], 'succeeded')  # actual matched text

    def test_phrase_alias_match_span_covers_the_full_variant_phrase(self):
        self.store.upsert([Word(
            term='figure out', category='verb', is_phrase=True,
            aliases=['figured it out', 'figuring it out', 'figures it out'],
        )], merge=False)
        words = self.store.words()
        source_id = self.tracker.register_subtitles('Test film', [
            Cue(0.0, 1.0, 'I finally figured it out.'),
        ])
        self.tracker.process_subtitle(source_id, 0, words, 0)

        active_ids = {w.id for w in words}
        word, sentence, start, end = self.tracker.pop(0, active_ids)
        self.assertEqual(word.term, 'figure out')
        self.assertEqual(sentence[start:end], 'figured it out')


if __name__ == '__main__':
    unittest.main()
