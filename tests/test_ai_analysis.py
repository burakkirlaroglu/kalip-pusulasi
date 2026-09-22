import re
import tempfile
import unittest
from pathlib import Path

from kalip_pusulasi.ai_analysis import AiAnalysisResult, NullAiAnalyzer
from kalip_pusulasi.core import Cue
from kalip_pusulasi.storage import Store

_CONTEXTUAL_USAGE = re.compile(r"^(?:at|to|for|by|with)\s*\+", re.I)


class NullAiAnalyzerTests(unittest.TestCase):
    def test_never_produces_fabricated_content_and_stays_offline(self):
        analyzer = NullAiAnalyzer()
        occurrence = {
            'id': 7, 'card_id': 1, 'matched_text': 'succeed',
            'previous_text': None, 'current_text': 'You will succeed.', 'next_text': None,
        }
        from kalip_pusulasi.core import Word
        result = analyzer.analyze(occurrence, Word(term='succeed', id=1))
        self.assertIsInstance(result, AiAnalysisResult)
        self.assertEqual(result.occurrence_id, 7)
        self.assertEqual(result.provider, 'none')
        self.assertTrue(result.meaning_in_context)
        self.assertEqual(result.similar_examples, [])
        self.assertTrue(result.generated_at)


class AiAnalysisCacheTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.path = Path(self.temp.name) / 'words.sqlite3'
        self.store = Store(self.path)
        self.word = next(
            word for word in self.store.words()
            if not _CONTEXTUAL_USAGE.match(word.term.strip())
        )
        cues = [Cue(0.0, 1.0, self.word.term), Cue(1.0, 2.0, 'next line')]
        self.source_id = self.store.register_subtitles('Test film', cues)
        inserted = self.store.record_subtitle_occurrences(self.source_id, 0, [self.word])
        self.assertTrue(inserted)
        self.occurrence = self.store.list_occurrences(self.word.id)[0]

    def tearDown(self):
        self.store.close()
        self.temp.cleanup()

    def test_missing_analysis_returns_none(self):
        self.assertIsNone(self.store.get_ai_analysis(self.occurrence['id']))

    def test_save_and_get_roundtrip(self):
        result = NullAiAnalyzer().analyze(self.occurrence, self.word)
        self.store.save_ai_analysis(
            self.occurrence['id'], result.provider, result.generated_at,
            {
                'meaning_in_context': result.meaning_in_context,
                'grammar_note': result.grammar_note,
                'idiom_note': result.idiom_note,
                'similar_examples': result.similar_examples,
            },
        )
        cached = self.store.get_ai_analysis(self.occurrence['id'])
        self.assertEqual(cached['provider'], 'none')
        self.assertEqual(cached['meaning_in_context'], result.meaning_in_context)
        self.assertEqual(cached['similar_examples'], [])

    def test_save_overwrites_existing_cache_entry(self):
        self.store.save_ai_analysis(self.occurrence['id'], 'none', '2024-01-01', {
            'meaning_in_context': 'first', 'grammar_note': '', 'idiom_note': '', 'similar_examples': [],
        })
        self.store.save_ai_analysis(self.occurrence['id'], 'none', '2024-01-02', {
            'meaning_in_context': 'second', 'grammar_note': '', 'idiom_note': '', 'similar_examples': [],
        })
        cached = self.store.get_ai_analysis(self.occurrence['id'])
        self.assertEqual(cached['meaning_in_context'], 'second')

    def test_deleting_card_cascades_to_analysis_cache(self):
        self.store.save_ai_analysis(self.occurrence['id'], 'none', '2024-01-01', {
            'meaning_in_context': 'x', 'grammar_note': '', 'idiom_note': '', 'similar_examples': [],
        })
        self.store.delete(self.word.id)
        self.assertIsNone(self.store.get_ai_analysis(self.occurrence['id']))


if __name__ == '__main__':
    unittest.main()
