"""Real Qt widgets, no real Mac capture. QT_QPA_PLATFORM=offscreen is useful in CI."""
import json
import tempfile
import unittest
from pathlib import Path

from PySide6.QtCore import QBuffer, QIODevice
from PySide6.QtGui import QColor, QImage
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QLabel

from kalip_pusulasi.ai_providers import AIAnalysisResult, AIAnalysisService, AIExample
from kalip_pusulasi.app import MainWindow, STYLE
from kalip_pusulasi.core import Word
from kalip_pusulasi.storage import Store
from kalip_pusulasi.widgets import LearningCardView


class FakeMacEngine:
    def windows(self):
        return [{'id': 42, 'label': 'TV — Test', 'apple_tv': True}]

    def capture_and_read(self, *_):
        image = QImage(500, 120, QImage.Format.Format_RGB32)
        image.fill(QColor('#202020'))
        buffer = QBuffer()
        buffer.open(QIODevice.OpenModeFlag.WriteOnly)
        image.save(buffer, 'PNG')
        return 'Despite the rain, we went out.', bytes(buffer.data())


class UITests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])
        cls.app.setStyle('Fusion')
        cls.app.setStyleSheet(STYLE)
        cls.app.setQuitOnLastWindowClosed(False)

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.window = MainWindow(Store(Path(self.temp.name) / 'words.sqlite3'))
        self.window.show()
        QTest.qWait(60)

    def tearDown(self):
        self.window.close()
        for _ in range(100):
            if self.window.closed_store:
                break
            QTest.qWait(20)
        self.assertTrue(self.window.closed_store, 'worker thread shuts down cleanly')
        self.temp.cleanup()

    def test_recall_buttons_and_storage(self):
        w = self.window
        w.tabs.setCurrentIndex(1)
        w.next_card()
        self.assertIsNotNone(w.current)
        self.assertFalse(w.revealed)
        w.card.reveal_button.click()
        self.assertTrue(w.revealed)
        current_id = w.current.id
        w.card.known_button.click()
        self.assertTrue(next(x for x in w.words if x.id == current_id).known)
        self.assertNotEqual(w.current.id, current_id)
        w.toggle_auto()
        self.assertTrue(w.auto.isActive())
        w.tabs.setCurrentIndex(2)
        self.assertFalse(w.auto.isActive())
        w.bulk.setPlainText(json.dumps([{
            'term': 'check in',
            'meaning': 'kayıt yaptırmak',
            'explanation': 'Yeni örnek.',
            'example': 'We check in today.',
            'translation': 'Bugün kayıt yaptırıyoruz.',
        }]))
        w.add_words()
        self.assertEqual(len(w.words), 41)
        w.search.setText('check in')
        self.assertEqual(w.table.rowCount(), 1)
        w.table.selectRow(0)
        self.assertEqual(w.current.term, 'check in')
        # Selecting a row auto-loads it into the structured edit form.
        self.assertEqual(w.form_term.text(), 'check in')
        self.assertEqual(w.form_example.text(), 'We check in today.')
        w.form_meaning.setText('yeni anlam')
        w.save_form_card()
        self.assertEqual(
            next(x for x in w.store.words() if x.term == 'check in').meaning,
            'yeni anlam',
        )
        w.show_floating()
        self.assertTrue(w.floating.isVisible())
        self.assertEqual(w.floating.card.term.text(), 'check in')

    def test_srt_seek_pause(self):
        w = self.window
        w.tabs.setCurrentIndex(3)
        w.open_subtitle_path(Path(__file__).resolve().parents[1] / 'demo.srt')
        w.toggle_srt()
        w.tick()
        self.assertEqual(w.current.term, 'despite')
        w.toggle_srt()
        frozen = w.position()
        QTest.qWait(150)
        self.assertEqual(w.position(), frozen)
        w.seek(7)
        w.toggle_srt()
        w.tick()
        self.assertEqual(w.current.term, 'as well')

    def test_worker_and_stale_result(self):
        w = self.window
        w.worker.engine = FakeMacEngine()
        w.windows.addItem('TV — Test', 42)
        w.start_capture()
        for _ in range(50):
            QTest.qWait(30)
            if w.current:
                break
        self.assertEqual(w.current.term, 'despite')
        token = w.token
        w.stop_capture()
        self.assertEqual(w.source, 'idle')
        self.assertIsNone(w.preview.pixmap()) if w.preview.pixmap() is None else self.assertTrue(w.preview.pixmap().isNull())
        w.work_completed(token, 'capture', ('I will give up.', b''), '')
        self.assertEqual(w.current.term, 'despite')

    def test_vocabulary_lab_draws_filters_and_excludes_known(self):
        w = self.window
        lab = w.vocabulary_lab
        self.assertEqual(w.tabs.tabText(4), 'Kelime Laboratuvarı')
        w.tabs.setCurrentIndex(4)

        self.assertIsNone(lab.current)
        lab.draw_card()
        self.assertIsNotNone(lab.current)
        self.assertFalse(lab.revealed)
        lab.card.reveal_button.click()
        self.assertTrue(lab.revealed)

        verb_index = next(
            i for i in range(lab.category_combo.count())
            if lab.category_combo.itemText(i).startswith('Fiil')
        )
        lab.category_combo.setCurrentIndex(verb_index)
        for _ in range(10):
            lab.draw_card()
            self.assertEqual(lab.current.category, 'verb')

        phrase_index = next(
            i for i in range(lab.category_combo.count())
            if lab.category_combo.itemText(i).startswith('Kalıp')
        )
        lab.category_combo.setCurrentIndex(phrase_index)
        for _ in range(10):
            lab.draw_card()
            self.assertTrue(lab.current.is_phrase)

        lab.category_combo.setCurrentIndex(verb_index)
        lab.draw_card()
        current_id = lab.current.id
        lab.card.known_button.click()
        self.assertTrue(next(x for x in w.store.words() if x.id == current_id).known)
        for _ in range(10):
            lab.draw_card()
            self.assertNotEqual(lab.current.id, current_id)

        # Independent from Hızlı tekrar's own RecallDeck.
        self.assertEqual(w.deck.queue, [])

    def test_word_family_hint_shown_in_main_panel_without_other_members_as_cards(self):
        w = self.window
        w.store.upsert([Word(
            term='successful', meaning='başarılı', category='adjective',
            word_family={
                'verb': {'term': 'succeed', 'meaning': '', 'example': '', 'translation': ''},
                'noun': {'term': 'success', 'meaning': '', 'example': '', 'translation': ''},
                'adjective': {'term': 'successful', 'meaning': '', 'example': '', 'translation': ''},
                'adverb': {'term': 'successfully', 'meaning': '', 'example': '', 'translation': ''},
            },
        )], merge=False)
        w.refresh_words()

        w.tabs.setCurrentIndex(2)
        w.render_table()
        row = next(r for r in range(w.table.rowCount()) if w.table.item(r, 0).text() == 'successful')
        w.table.selectRow(row)
        w.preview_selected()

        self.assertEqual(w.current.term, 'successful')
        self.assertTrue(w.revealed)
        self.assertTrue(w.family_label.isVisible())
        for form in ('succeed', 'success', 'successfully'):
            self.assertIn(form, w.family_label.text())

        # None of the other family members need to exist as cards for the hint to show.
        terms = {word.term for word in w.words}
        self.assertNotIn('succeed', terms)
        self.assertNotIn('success', terms)
        self.assertNotIn('successfully', terms)

    def test_vocabulary_lab_card_with_word_family_only(self):
        w = self.window
        lab = w.vocabulary_lab
        w.tabs.setCurrentIndex(4)

        lab.current = Word(
            term='succeed', meaning='başarmak', category='verb',
            word_family={
                'verb': {'term': 'succeed', 'meaning': 'başarmak', 'example': 'I will succeed.', 'translation': 'Başaracağım.'},
                'noun': {'term': 'success', 'meaning': 'başarı', 'example': '', 'translation': ''},
            },
        )
        lab.revealed = True
        lab.render_card()

        self.assertTrue(lab.family_section.title.isVisible())
        self.assertEqual(lab.family_section.grid.count(), 2)
        self.assertFalse(lab.usages_section.title.isVisible())
        self.assertEqual(lab.usages_section.grid.count(), 0)

    def test_vocabulary_lab_card_with_related_usages_only(self):
        w = self.window
        lab = w.vocabulary_lab
        w.tabs.setCurrentIndex(4)

        lab.current = Word(
            term='used to', meaning='eskiden yapardı', category='verb', is_phrase=True,
            related_usages=[
                {'title': 'Past habit', 'pattern': 'used to + V1', 'meaning': '', 'example': 'I used to work at night.', 'translation': 'Eskiden geceleri çalışırdım.'},
                {'title': 'Be accustomed to', 'pattern': 'be used to + V-ing', 'meaning': '', 'example': '', 'translation': ''},
            ],
        )
        lab.revealed = True
        lab.render_card()

        self.assertFalse(lab.family_section.title.isVisible())
        self.assertEqual(lab.family_section.grid.count(), 0)
        self.assertTrue(lab.usages_section.title.isVisible())
        self.assertEqual(lab.usages_section.grid.count(), 2)

    def test_vocabulary_lab_card_with_both_family_and_usages(self):
        w = self.window
        lab = w.vocabulary_lab
        w.tabs.setCurrentIndex(4)

        lab.current = Word(
            term='succeed', meaning='başarmak', category='verb',
            word_family={
                'verb': {'term': 'succeed', 'meaning': '', 'example': '', 'translation': ''},
                'noun': {'term': 'success', 'meaning': '', 'example': '', 'translation': ''},
                'adjective': {'term': 'successful', 'meaning': '', 'example': '', 'translation': ''},
                'adverb': {'term': 'successfully', 'meaning': '', 'example': '', 'translation': ''},
            },
            related_usages=[
                {'title': 't', 'pattern': 'p', 'meaning': '', 'example': '', 'translation': ''},
            ],
        )
        lab.revealed = True
        lab.render_card()

        self.assertTrue(lab.family_section.title.isVisible())
        self.assertEqual(lab.family_section.grid.count(), 4)
        self.assertTrue(lab.usages_section.title.isVisible())
        self.assertEqual(lab.usages_section.grid.count(), 1)

        # exactly the current card's own form is highlighted among its family
        highlighted = [
            lab.family_section.grid.itemAt(i).widget()
            for i in range(lab.family_section.grid.count())
            if '#f6c85f' in lab.family_section.grid.itemAt(i).widget().styleSheet()
        ]
        self.assertEqual(len(highlighted), 1)

    def test_vocabulary_lab_card_with_neither_family_nor_usages(self):
        w = self.window
        lab = w.vocabulary_lab
        w.tabs.setCurrentIndex(4)

        lab.current = Word(term='ancient', meaning='antik', category='adjective')
        lab.revealed = True
        lab.render_card()

        self.assertFalse(lab.family_section.title.isVisible())
        self.assertEqual(lab.family_section.grid.count(), 0)
        self.assertFalse(lab.usages_section.title.isVisible())
        self.assertEqual(lab.usages_section.grid.count(), 0)


class LearningCardViewTests(unittest.TestCase):
    """Lightweight widget-only tests: no MainWindow/Store needed, since
    LearningCardView renders purely off a Word instance."""

    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def test_renders_a_basic_legacy_card_with_no_optional_sections(self):
        view = LearningCardView()
        view.update_word(Word(term='ancient', meaning='antik', category='adjective'))

        self.assertEqual(view.term_label.text(), 'ANCIENT')
        self.assertFalse(view.family_section.isVisible())
        self.assertFalse(view.usages_section.isVisible())

    def test_renders_a_card_with_word_family_only(self):
        view = LearningCardView()
        view.show()
        view.update_word(Word(
            term='succeed', meaning='başarmak', category='verb',
            word_family={
                'verb': {'term': 'succeed', 'meaning': '', 'example': '', 'translation': ''},
                'noun': {'term': 'success', 'meaning': '', 'example': '', 'translation': ''},
            },
        ))

        self.assertTrue(view.family_section.isVisible())
        self.assertEqual(view.family_section.grid.count(), 2)
        self.assertFalse(view.usages_section.isVisible())

    def test_renders_a_card_with_related_usages_only(self):
        view = LearningCardView()
        view.show()
        view.update_word(Word(
            term='used to', meaning='eskiden yapardı', category='verb', is_phrase=True,
            related_usages=[
                {'title': 'Past habit', 'pattern': 'used to + V1', 'meaning': '', 'example': '', 'translation': ''},
            ],
        ))

        self.assertFalse(view.family_section.isVisible())
        self.assertTrue(view.usages_section.isVisible())
        self.assertEqual(view.usages_section.grid.count(), 1)

    def test_renders_a_card_with_both_sections(self):
        view = LearningCardView()
        view.show()
        view.update_word(Word(
            term='succeed', meaning='başarmak', category='verb',
            word_family={
                'verb': {'term': 'succeed', 'meaning': '', 'example': '', 'translation': ''},
                'noun': {'term': 'success', 'meaning': '', 'example': '', 'translation': ''},
            },
            related_usages=[
                {'title': 't', 'pattern': 'p', 'meaning': '', 'example': '', 'translation': ''},
            ],
        ))

        self.assertTrue(view.family_section.isVisible())
        self.assertTrue(view.usages_section.isVisible())

    def test_current_family_member_is_marked_correctly(self):
        view = LearningCardView()
        view.update_word(Word(
            term='success', meaning='başarı', category='noun',
            word_family={
                'verb': {'term': 'succeed', 'meaning': '', 'example': '', 'translation': ''},
                'noun': {'term': 'success', 'meaning': '', 'example': '', 'translation': ''},
            },
        ))

        grid = view.family_section.grid
        highlighted = [
            grid.itemAt(i).widget()
            for i in range(grid.count())
            if '#f6c85f' in grid.itemAt(i).widget().styleSheet()
        ]
        self.assertEqual(len(highlighted), 1)


class StudyModeIntegrationTests(unittest.TestCase):
    """MainWindow-level Study Mode tests: navigation, subtitle-context
    independence, known-action reuse, and Mini Mode coexistence."""

    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])
        cls.app.setStyle('Fusion')
        cls.app.setStyleSheet(STYLE)
        cls.app.setQuitOnLastWindowClosed(False)

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.window = MainWindow(Store(Path(self.temp.name) / 'words.sqlite3'))
        self.window.show()
        QTest.qWait(60)

    def tearDown(self):
        self.window.close()
        for _ in range(100):
            if self.window.closed_store:
                break
            QTest.qWait(20)
        self.assertTrue(self.window.closed_store, 'worker thread shuts down cleanly')
        self.temp.cleanup()

    def _load_and_start_srt(self, w):
        w.tabs.setCurrentIndex(3)
        w.open_subtitle_path(Path(__file__).resolve().parents[1] / 'demo.srt')
        w.toggle_srt()

    def _queue_all_cues(self, w):
        import time as _time
        now = _time.monotonic()
        for index in range(len(w.cues)):
            w.matcher.process_subtitle(w.subtitle_source_id, index, w.words, now)
        return now

    def test_tam_sayfa_calis_opens_a_dedicated_top_level_window(self):
        w = self.window
        self._load_and_start_srt(w)
        w.tick()

        self.assertFalse(w.study_window.isVisible())
        w.show_study_mode()
        self.assertTrue(w.study_window.isVisible())
        self.assertTrue(w.study_window.isWindow(), 'must be a top-level window, not embedded in the tab system')
        self.assertNotIn(w.study_window, [w.tabs.widget(i) for i in range(w.tabs.count())])

    def test_opening_twice_does_not_create_a_duplicate_window(self):
        w = self.window
        self._load_and_start_srt(w)
        w.tick()

        w.show_study_mode()
        first = w.study_window
        w.show_study_mode()
        self.assertIs(w.study_window, first)

    def test_closing_study_mode_does_not_stop_subtitle_tracker(self):
        w = self.window
        self._load_and_start_srt(w)
        w.tick()
        self.assertEqual(w.source, 'srt')
        self.assertTrue(w.srt_playing)

        w.show_study_mode()
        w.study_window.close()

        self.assertFalse(w.study_window.isVisible())
        self.assertEqual(w.source, 'srt', 'closing the window must not touch tracker state')
        self.assertTrue(w.srt_playing)

    def test_study_mode_can_be_reopened_after_closing(self):
        w = self.window
        self._load_and_start_srt(w)
        w.tick()

        w.show_study_mode()
        instance = w.study_window
        w.study_window.close()
        self.assertFalse(w.study_window.isVisible())

        w.show_study_mode()
        self.assertTrue(w.study_window.isVisible())
        self.assertIs(w.study_window, instance, 'the same retained instance is reused, not recreated')

    def test_multiple_queued_matches_do_not_instantly_replace_active_card(self):
        w = self.window
        self._load_and_start_srt(w)
        now = self._queue_all_cues(w)

        active_ids = {word.id for word in w.words if not word.known}
        match = w.matcher.pop(now, active_ids)
        w.display(match[0], match[1])
        w.study_window.note_background_hit(match[0], match[1])
        w.show_study_mode()

        self.assertGreater(len(w.matcher.pending), 0, 'later matches remain queued, not discarded')
        self.assertEqual(w.study_window.controller.current()[0].term, match[0].term)

    def test_manual_next_hit_advances_correctly(self):
        w = self.window
        self._load_and_start_srt(w)
        now = self._queue_all_cues(w)

        active_ids = {word.id for word in w.words if not word.known}
        first = w.matcher.pop(now, active_ids)
        w.display(first[0], first[1])
        w.study_window.note_background_hit(first[0], first[1])
        w.show_study_mode()

        self.assertEqual(w.study_window.controller.current()[0].term, first[0].term)
        w.study_mode_next()
        second_term = w.study_window.controller.current()[0].term
        self.assertNotEqual(second_term, first[0].term)
        self.assertEqual(w.current.term, second_term, 'manual advance keeps Mini Mode in lockstep')

    def test_previous_hit_returns_to_an_actual_previously_displayed_hit(self):
        w = self.window
        self._load_and_start_srt(w)
        now = self._queue_all_cues(w)

        active_ids = {word.id for word in w.words if not word.known}
        match = w.matcher.pop(now, active_ids)
        w.display(match[0], match[1])
        w.study_window.note_background_hit(match[0], match[1])
        w.show_study_mode()

        w.study_mode_next()
        second_term = w.study_window.controller.current()[0].term
        w.study_window._on_previous_clicked()
        self.assertEqual(w.study_window.controller.current()[0].term, match[0].term)
        self.assertNotEqual(w.study_window.controller.current()[0].term, second_term)

    def test_live_subtitle_context_updates_without_changing_active_card(self):
        w = self.window
        self._load_and_start_srt(w)
        w.tick()
        w.show_study_mode()
        shown_before = w.study_window.controller.current()

        w.seek(21)
        w.tick()  # advances subtitle context; must not have been forced by this test to re-pop

        self.assertEqual(w.study_window.controller.current(), shown_before)

    def test_known_action_uses_existing_known_card_behavior(self):
        w = self.window
        self._load_and_start_srt(w)
        w.tick()
        w.show_study_mode()
        word_shown = w.study_window.controller.current()[0]

        w.study_mode_known()

        self.assertTrue(next(x for x in w.store.words() if x.id == word_shown.id).known)

    def test_mini_mode_still_works_alongside_study_mode(self):
        w = self.window
        self._load_and_start_srt(w)
        w.tick()
        self.assertIsNotNone(w.current)
        w.show_study_mode()
        # Mini Mode's own Card widget keeps reflecting w.current as always.
        self.assertEqual(w.card.term.text(), w.current.term)


class _RecordingFakeProvider:
    """Test double conforming to the AIProvider protocol. Never touches the
    network — records what it was called with and returns a canned result
    (overridable per-test via the `next_result` class attribute)."""

    instances = []
    next_result = AIAnalysisResult(contextual_meaning='fake result', examples=[])

    def __init__(self, *init_args):
        self.init_args = init_args
        self.calls = []
        _RecordingFakeProvider.instances.append(self)

    def analyze_context(self, request):
        import threading
        self.calls.append((request, threading.get_ident()))
        return _RecordingFakeProvider.next_result


class _FailingFakeProvider:
    def __init__(self, *init_args):
        pass

    def analyze_context(self, request):
        raise RuntimeError('simulated provider failure')


class AIContextAnalysisTests(unittest.TestCase):
    """Full-stack tests for pluggable AI context analysis: provider
    dispatch, caching, threading, and error handling. No real OpenAI/
    Anthropic/Ollama network calls are made — a fake provider is always
    injected via AIAnalysisService(provider_classes=...)."""

    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])
        cls.app.setStyle('Fusion')
        cls.app.setStyleSheet(STYLE)
        cls.app.setQuitOnLastWindowClosed(False)

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.window = MainWindow(Store(Path(self.temp.name) / 'words.sqlite3'))
        self.window.show()
        QTest.qWait(60)
        _RecordingFakeProvider.instances = []
        _RecordingFakeProvider.next_result = AIAnalysisResult(contextual_meaning='fake result', examples=[])

    def tearDown(self):
        self.window.close()
        for _ in range(100):
            if self.window.closed_store:
                break
            QTest.qWait(20)
        self.temp.cleanup()

    def _prepare_hit(self, w, env=None):
        w.ai_service = AIAnalysisService(
            env=env or {},
            provider_classes={
                'openai': _RecordingFakeProvider,
                'anthropic': _RecordingFakeProvider,
                'ollama': _RecordingFakeProvider,
            },
        )
        w.tabs.setCurrentIndex(3)
        w.open_subtitle_path(Path(__file__).resolve().parents[1] / 'demo.srt')
        w.toggle_srt()
        w.tick()
        w.show_study_mode()

    def _select_provider(self, w, key):
        combo = w.study_window.provider_combo
        index = combo.findData(key)
        combo.setCurrentIndex(index)

    def _wait_until_idle(self, w, timeout_ms=3000):
        waited = 0
        while w._ai_in_flight and waited < timeout_ms:
            QTest.qWait(20)
            waited += 20

    def test_request_uses_active_hit_snapshot_not_live_subtitle_at_click_time(self):
        w = self.window
        self._prepare_hit(w, env={'OLLAMA_MODEL': 'llama3.1'})
        frozen = w.study_window.controller.current()[1]

        # Advance the live subtitle stream far past the original hit before analyzing.
        w.seek(28)
        w.tick()
        self.assertNotEqual(w.live_text, frozen.current_subtitle)

        w.on_ai_analyze_requested()
        self._wait_until_idle(w)

        sent_request = _RecordingFakeProvider.instances[0].calls[0][0]
        self.assertEqual(sent_request.current_subtitle, frozen.current_subtitle)
        self.assertEqual(sent_request.target, frozen.target)

    def test_openai_provider_selected_is_called(self):
        w = self.window
        self._prepare_hit(w, env={'OPENAI_API_KEY': 'fake-key-not-real'})
        self._select_provider(w, 'openai')
        w.on_ai_analyze_requested()
        self._wait_until_idle(w)
        self.assertEqual(len(_RecordingFakeProvider.instances), 1)
        self.assertEqual(len(_RecordingFakeProvider.instances[0].calls), 1)

    def test_anthropic_provider_selected_is_called(self):
        w = self.window
        self._prepare_hit(w, env={'ANTHROPIC_API_KEY': 'fake-key-not-real'})
        self._select_provider(w, 'anthropic')
        w.on_ai_analyze_requested()
        self._wait_until_idle(w)
        self.assertEqual(len(_RecordingFakeProvider.instances), 1)

    def test_ollama_provider_selected_is_called(self):
        w = self.window
        self._prepare_hit(w, env={})
        self._select_provider(w, 'ollama')
        w.on_ai_analyze_requested()
        self._wait_until_idle(w)
        self.assertEqual(len(_RecordingFakeProvider.instances), 1)

    def test_missing_api_key_shows_error_and_makes_no_call(self):
        w = self.window
        self._prepare_hit(w, env={})  # no OPENAI_API_KEY
        self._select_provider(w, 'openai')
        w.on_ai_analyze_requested()
        self.assertEqual(len(_RecordingFakeProvider.instances), 0)
        self.assertFalse(w._ai_in_flight)

    def test_no_silent_fallback_to_another_provider_when_unconfigured(self):
        w = self.window
        # Only Ollama is usable; OpenAI has no key.
        self._prepare_hit(w, env={})
        self._select_provider(w, 'openai')
        w.on_ai_analyze_requested()
        self._wait_until_idle(w)
        # No provider (including Ollama) was ever constructed/called.
        self.assertEqual(len(_RecordingFakeProvider.instances), 0)

    def test_cache_hit_avoids_second_provider_call(self):
        w = self.window
        self._prepare_hit(w, env={})
        w.on_ai_analyze_requested()
        self._wait_until_idle(w)
        self.assertEqual(sum(len(p.calls) for p in _RecordingFakeProvider.instances), 1)

        w.on_ai_analyze_requested()
        self._wait_until_idle(w)
        self.assertEqual(sum(len(p.calls) for p in _RecordingFakeProvider.instances), 1)

    def test_different_provider_produces_a_separate_cache_entry(self):
        w = self.window
        self._prepare_hit(w, env={'OPENAI_API_KEY': 'fake-key-not-real'})

        self._select_provider(w, 'ollama')
        w.on_ai_analyze_requested()
        self._wait_until_idle(w)

        self._select_provider(w, 'openai')
        w.on_ai_analyze_requested()
        self._wait_until_idle(w)

        # Two distinct providers, each actually called once (no cache collision).
        self.assertEqual(len(_RecordingFakeProvider.instances), 2)
        self.assertEqual(sum(len(p.calls) for p in _RecordingFakeProvider.instances), 2)

    def test_api_call_runs_off_the_qt_main_thread(self):
        import threading
        w = self.window
        self._prepare_hit(w, env={})
        main_thread_id = threading.get_ident()

        w.on_ai_analyze_requested()
        self._wait_until_idle(w)

        call_thread_id = _RecordingFakeProvider.instances[0].calls[0][1]
        self.assertNotEqual(call_thread_id, main_thread_id)

    def test_duplicate_clicks_while_running_do_not_create_duplicate_calls(self):
        w = self.window
        self._prepare_hit(w, env={})
        w.on_ai_analyze_requested()
        w.on_ai_analyze_requested()
        w.on_ai_analyze_requested()
        self._wait_until_idle(w)
        self.assertEqual(sum(len(p.calls) for p in _RecordingFakeProvider.instances), 1)

    def test_error_restores_button_and_loading_state(self):
        w = self.window
        self._prepare_hit(w, env={})
        w.ai_service = AIAnalysisService(
            env={}, provider_classes={'ollama': _FailingFakeProvider, 'openai': _FailingFakeProvider, 'anthropic': _FailingFakeProvider},
        )
        w.on_ai_analyze_requested()
        self._wait_until_idle(w)
        self.assertFalse(w._ai_in_flight)
        self.assertTrue(w.study_window.analyze_button.isEnabled())
        self.assertFalse(w.study_window.ai_loading_label.isVisible())

    def test_app_works_with_no_cloud_provider_configured(self):
        w = self.window
        self._prepare_hit(w, env={})  # neither OPENAI_API_KEY nor ANTHROPIC_API_KEY set
        # Default selection (Ollama) still works fully offline-adjacent (local only).
        self.assertEqual(w.study_window.selected_provider(), 'ollama')
        w.on_ai_analyze_requested()
        self._wait_until_idle(w)
        self.assertEqual(len(_RecordingFakeProvider.instances), 1)
        # The rest of the app is unaffected: Mini Mode still has a current card.
        self.assertIsNotNone(w.current)

    def test_api_key_never_appears_in_persisted_settings_or_ui(self):
        w = self.window
        secret = 'sk-should-never-be-persisted-or-shown'
        self._prepare_hit(w, env={'OPENAI_API_KEY': secret})
        self._select_provider(w, 'openai')
        w.on_ai_analyze_requested()
        self._wait_until_idle(w)

        self.assertNotIn(secret, (w.store.get_setting('ai_provider') or ''))
        self.assertNotIn(secret, w.study_window.provider_status_label.text())
        self.assertNotIn(secret, w.study_window.provider_model_label.text())
        self.assertNotIn(secret, w.study_window.windowTitle())

    # -- Context Snapshot: additive to the existing AI analysis content ----

    def _load_custom_srt(self, w, subtitle_text, env=None):
        w.ai_service = AIAnalysisService(
            env=env or {},
            provider_classes={
                'openai': _RecordingFakeProvider,
                'anthropic': _RecordingFakeProvider,
                'ollama': _RecordingFakeProvider,
            },
        )
        srt_path = Path(self.temp.name) / 'custom.srt'
        srt_path.write_text(subtitle_text)
        w.tabs.setCurrentIndex(3)
        w.open_subtitle_path(srt_path)
        w.toggle_srt()
        w.tick()
        w.show_study_mode()

    def _panel_text(self, w):
        panel = w.study_window.ai_panel._content
        return '\n'.join(child.text() for child in panel.findChildren(QLabel))

    def test_all_existing_ai_fields_still_render_after_the_change(self):
        w = self.window
        _RecordingFakeProvider.next_result = AIAnalysisResult(
            contextual_meaning='meaning-x', grammar_role='role-x',
            pattern_or_type='pattern-x', explanation_tr='aciklama-x',
            confusion_note='confusion-x',
            examples=[AIExample(english='English one.', turkish='Turkce bir.')],
        )
        self._prepare_hit(w, env={})
        w.on_ai_analyze_requested()
        self._wait_until_idle(w)

        rendered = self._panel_text(w)
        for expected in (
            'meaning-x', 'role-x', 'pattern-x', 'aciklama-x', 'confusion-x',
            'English one.', 'Turkce bir.',
        ):
            self.assertIn(expected, rendered, f'{expected!r} must still render')

    def test_existing_examples_and_explanation_remain_visible(self):
        w = self.window
        _RecordingFakeProvider.next_result = AIAnalysisResult(
            contextual_meaning='m', explanation_tr='the turkish explanation',
            examples=[
                AIExample(english='First example.', turkish='Ilk ornek.'),
                AIExample(english='Second example.', turkish='Ikinci ornek.'),
            ],
        )
        self._prepare_hit(w, env={})
        w.on_ai_analyze_requested()
        self._wait_until_idle(w)

        rendered = self._panel_text(w)
        self.assertIn('the turkish explanation', rendered)
        self.assertIn('First example.', rendered)
        self.assertIn('Second example.', rendered)

    def test_previous_current_next_render_in_context_snapshot(self):
        w = self.window
        w.store.upsert([Word(term='used to', category='verb', is_phrase=True)], merge=False)
        w.refresh_words()
        self._load_custom_srt(w, (
            "1\n00:00:00,000 --> 00:00:03,000\nI worked there for years.\n\n"
            "2\n00:00:03,000 --> 00:00:06,000\nI used to work there when I was younger.\n\n"
            "3\n00:00:06,000 --> 00:00:09,000\nBut I left a long time ago.\n\n"
        ))
        w.seek(3)
        w.tick()
        w.show_study_mode()
        w.on_ai_analyze_requested()
        self._wait_until_idle(w)

        context = w.study_window.ai_panel.context_view
        self.assertEqual(context.previous_label.text(), 'I worked there for years.')
        self.assertEqual(context.next_label.text(), 'But I left a long time ago.')
        self.assertIn('used to', context.current_label.text())

    def test_current_matched_word_is_highlighted(self):
        w = self.window
        self._load_custom_srt(w, (
            "1\n00:00:00,000 --> 00:00:03,000\nDespite the rain, we went out.\n\n"
        ))
        w.tick()
        w.on_ai_analyze_requested()
        self._wait_until_idle(w)
        html = w.study_window.ai_panel.context_view.current_label.text()
        self.assertIn('<span style="color:#f6c85f; font-weight:700;">Despite</span>', html)

    def test_matched_phrase_is_highlighted(self):
        w = self.window
        self._load_custom_srt(w, (
            "1\n00:00:00,000 --> 00:00:03,000\nI need to figure out the problem.\n\n"
        ))
        w.tick()
        w.on_ai_analyze_requested()
        self._wait_until_idle(w)
        html = w.study_window.ai_panel.context_view.current_label.text()
        self.assertIn('<span style="color:#f6c85f; font-weight:700;">figure out</span>', html)

    def test_alias_variant_is_highlighted_using_actual_matched_text(self):
        w = self.window
        w.store.upsert([Word(
            term='figure out', category='verb', is_phrase=True,
            aliases=['figured it out', 'figuring it out', 'figures it out'],
        )], merge=False)
        w.refresh_words()
        self._load_custom_srt(w, (
            "1\n00:00:00,000 --> 00:00:03,000\nI finally figured it out.\n\n"
        ))
        current = w.study_window.controller.current()
        self.assertIsNotNone(current)
        self.assertEqual(current[0].term, 'figure out')  # canonical term on the card
        self.assertEqual(current[1].matched_text, 'figured it out')  # actual matched text

        w.on_ai_analyze_requested()
        self._wait_until_idle(w)
        html = w.study_window.ai_panel.context_view.current_label.text()
        self.assertIn('<span style="color:#f6c85f; font-weight:700;">figured it out</span>', html)
        self.assertNotIn('>figure out<', html)

    def test_inflected_form_is_highlighted_correctly(self):
        w = self.window
        w.store.upsert([Word(
            term='succeed', category='verb', aliases=['succeeds', 'succeeded', 'succeeding'],
        )], merge=False)
        w.refresh_words()
        self._load_custom_srt(w, (
            "1\n00:00:00,000 --> 00:00:03,000\nShe finally succeeded after years.\n\n"
        ))
        current = w.study_window.controller.current()
        self.assertIsNotNone(current)
        self.assertEqual(current[0].term, 'succeed')
        self.assertEqual(current[1].matched_text, 'succeeded')

    def test_canonical_term_and_matched_text_may_differ_in_the_sent_request(self):
        w = self.window
        self._load_custom_srt(w, (
            "1\n00:00:00,000 --> 00:00:03,000\nI'm looking forward to seeing you.\n\n"
        ))
        w.store.upsert([Word(
            term='look forward to', category='verb', is_phrase=True,
            aliases=['looking forward to', 'looked forward to'],
        )], merge=False)
        w.refresh_words()
        w.tick()
        w.on_ai_analyze_requested()
        self._wait_until_idle(w)

        sent_request = _RecordingFakeProvider.instances[0].calls[0][0]
        self.assertEqual(sent_request.target, 'look forward to')
        self.assertEqual(sent_request.matched_text, 'looking forward to')

    def test_duplicate_occurrences_highlight_the_correct_span(self):
        w = self.window
        w.store.upsert([Word(term='to', category='')], merge=False)
        w.refresh_words()
        self._load_custom_srt(w, (
            "1\n00:00:00,000 --> 00:00:03,000\n"
            "I went to the office to talk to my manager.\n\n"
        ))

        current = w.study_window.controller.current()
        self.assertIsNotNone(current)
        self.assertEqual(current[0].term, 'to')
        sentence = current[1].current_subtitle
        first_to_index = sentence.index('to')
        # The occurrence that actually got queued/analyzed is the first "to";
        # its highlighted span must match that exact position, not a guess.
        self.assertEqual(current[1].match_start, first_to_index)

        w.on_ai_analyze_requested()
        self._wait_until_idle(w)
        html = w.study_window.ai_panel.context_view.current_label.text()
        # Exactly one highlighted span in the whole line.
        self.assertEqual(html.count('<span style="color:#f6c85f; font-weight:700;">'), 1)

    def test_live_subtitle_change_does_not_mutate_displayed_context_snapshot(self):
        w = self.window
        self._prepare_hit(w, env={})
        w.on_ai_analyze_requested()
        self._wait_until_idle(w)
        before = w.study_window.ai_panel.context_view.current_label.text()

        w.seek(28)
        w.tick()

        after = w.study_window.ai_panel.context_view.current_label.text()
        self.assertEqual(before, after)

    def test_ai_request_and_context_snapshot_share_the_same_frozen_occurrence(self):
        w = self.window
        self._prepare_hit(w, env={})
        w.on_ai_analyze_requested()
        self._wait_until_idle(w)

        sent_request = _RecordingFakeProvider.instances[0].calls[0][0]
        displayed_current = w.study_window.controller.current()[1]
        self.assertIs(sent_request, displayed_current)

    def test_cached_result_displays_the_context_paired_with_that_request(self):
        w = self.window
        self._prepare_hit(w, env={})
        w.on_ai_analyze_requested()
        self._wait_until_idle(w)
        first_context_html = w.study_window.ai_panel.context_view.current_label.text()

        # Reset the panel (simulating navigation away and back), then re-request:
        # this must hit the cache and still show the SAME paired context.
        w.study_window.ai_panel.reset()
        self.assertFalse(w.study_window.ai_panel.context_view.isVisible())

        w.on_ai_analyze_requested()
        self.assertEqual(len(_RecordingFakeProvider.instances[0].calls), 1, 'cache hit: no second call')
        self.assertEqual(w.study_window.ai_panel.context_view.current_label.text(), first_context_html)

    def test_legacy_data_without_match_span_does_not_crash(self):
        w = self.window
        self._prepare_hit(w, env={})
        # Simulate an older in-memory snapshot built before match spans existed.
        word, old_request = w.study_window.controller.current()
        from kalip_pusulasi.ai_providers import ContextAnalysisRequest
        legacy_request = ContextAnalysisRequest(
            target=old_request.target,
            previous_subtitle=old_request.previous_subtitle,
            current_subtitle=old_request.current_subtitle,
            next_subtitle=old_request.next_subtitle,
            # match_start/match_end default to -1 (no span info at all)
        )
        w.study_window.controller.history[w.study_window.controller.index] = (word, legacy_request)

        w.on_ai_analyze_requested()  # must not raise
        self._wait_until_idle(w)

        html = w.study_window.ai_panel.context_view.current_label.text()
        self.assertNotIn('<span', html, 'no span info means no (incorrect) highlight, not a guess')
        self.assertEqual(html, legacy_request.current_subtitle)


if __name__ == '__main__':
    unittest.main()
