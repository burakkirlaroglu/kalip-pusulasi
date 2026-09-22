"""Tests for the additive Context Snapshot presentation: highlight_span()
(pure string logic) and ContextSnapshotView (a Qt widget, but presentation
only — no matching, no AI, no Store)."""
import unittest

from PySide6.QtWidgets import QApplication

from kalip_pusulasi.widgets import ContextSnapshotView, highlight_span


class HighlightSpanTests(unittest.TestCase):
    def test_highlights_a_single_word(self):
        html = highlight_span("I used to work here.", 2, 6)
        self.assertIn('<span style="color:#f6c85f; font-weight:700;">used</span>', html)
        self.assertTrue(html.startswith("I "))
        self.assertTrue(html.endswith(" to work here."))

    def test_highlights_a_phrase(self):
        text = "I finally figured it out."
        html = highlight_span(text, 10, 24)
        self.assertIn(
            '<span style="color:#f6c85f; font-weight:700;">figured it out</span>', html
        )

    def test_highlights_an_inflected_form_not_the_canonical_term(self):
        # canonical term is "succeed"; the actual span covers "succeeded".
        text = "She finally succeeded."
        html = highlight_span(text, 12, 21)
        self.assertIn(
            '<span style="color:#f6c85f; font-weight:700;">succeeded</span>', html
        )
        self.assertNotIn(">succeed<", html)

    def test_highlights_only_the_specific_duplicate_occurrence(self):
        text = "I went to the office to talk to my manager."
        # The *second* "to" (index 1) is the one that was actually queued/analyzed.
        html = highlight_span(text, 21, 23)
        self.assertEqual(
            html,
            "I went to the office "
            '<span style="color:#f6c85f; font-weight:700;">to</span>'
            " talk to my manager.",
        )
        # Confirm the first and third "to" are NOT wrapped.
        self.assertTrue(html.startswith("I went to the office "))
        self.assertTrue(html.endswith(" talk to my manager."))

    def test_invalid_span_falls_back_to_plain_escaped_text_without_guessing(self):
        text = "I went to the office to talk to my manager."
        html = highlight_span(text, -1, -1)
        self.assertNotIn("<span", html)
        self.assertEqual(html, text)

    def test_out_of_range_span_falls_back_safely(self):
        text = "short"
        html = highlight_span(text, 10, 20)
        self.assertNotIn("<span", html)
        self.assertEqual(html, text)

    def test_escapes_html_special_characters_outside_the_span(self):
        text = "He said <hi> & left."
        html = highlight_span(text, 9, 11)  # "hi" inside the angle brackets
        self.assertIn("&lt;", html)
        self.assertIn("&gt;", html)
        self.assertIn("&amp;", html)
        self.assertIn('<span style="color:#f6c85f; font-weight:700;">hi</span>', html)


class ContextSnapshotViewTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def test_renders_previous_current_next_with_highlight(self):
        view = ContextSnapshotView()
        view.set_snapshot(
            "I worked there for several years.",
            "I used to work there when I was younger.",
            "But I left a long time ago.",
            2, 9,
        )
        self.assertEqual(view.previous_label.text(), "I worked there for several years.")
        self.assertIn(
            '<span style="color:#f6c85f; font-weight:700;">used to</span>',
            view.current_label.text(),
        )
        self.assertEqual(view.next_label.text(), "But I left a long time ago.")

    def test_missing_previous_and_next_show_placeholder(self):
        view = ContextSnapshotView()
        view.set_snapshot("", "Current line.", "", 0, 7)
        self.assertEqual(view.previous_label.text(), "—")
        self.assertEqual(view.next_label.text(), "—")

    def test_does_not_expose_raw_match_indices_in_visible_text(self):
        view = ContextSnapshotView()
        view.set_snapshot("prev", "current sentence", "next", 8, 16)
        for text in (view.previous_label.text(), view.current_label.text(), view.next_label.text()):
            self.assertNotIn("match_start", text)
            self.assertNotIn("match_end", text)


if __name__ == "__main__":
    unittest.main()
