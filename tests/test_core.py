import json
import tempfile
import unittest
from pathlib import Path

from kalip_pusulasi.core import MatchQueue, RecallDeck, Word, match_words, parse_bulk, parse_subtitles, parse_time
from kalip_pusulasi.storage import Store


class CoreTests(unittest.TestCase):
    def test_boundaries_and_variants(self):
        words = [Word('bow', id=1), Word('get his hands on', aliases=['got my hands on'], id=2)]
        self.assertEqual(match_words('a rainbow', words), [])
        self.assertEqual(match_words('I got my hands on it!', words), [words[1]])
        words[1].known = True
        self.assertEqual(match_words('I got my hands on it!', words), [])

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

    def test_html_backup_compatibility(self):
        path = Path(self.temp.name) / 'html.json'
        path.write_text(json.dumps({'version': 1, 'words': [{'id':'s0','term':'despite','meaning':'rağmen','known':True}]}))
        self.store.import_json(path)
        self.assertTrue(self.store.words()[0].known)


if __name__ == '__main__':
    unittest.main()
