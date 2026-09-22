import unittest

from kalip_pusulasi.core import Word
from kalip_pusulasi.study_mode import StudyModeController


def word(term, **kwargs):
    return Word(term=term, **kwargs)


class StudyModeControllerTests(unittest.TestCase):
    """Pure-Python tests: no Qt needed, since the controller has zero
    Qt/matching/storage dependencies by design."""

    def test_multiple_queued_matches_do_not_instantly_replace_the_active_hit(self):
        controller = StudyModeController()
        controller.show_newest(word('a'), 'quote a')
        # A natural background pop must not change what's currently shown.
        controller.append(word('b'), 'quote b')
        controller.append(word('c'), 'quote c')
        self.assertEqual(controller.current()[0].term, 'a')

    def test_next_hit_advances_through_existing_history_before_popping_new(self):
        controller = StudyModeController()
        controller.show_newest(word('a'), '')
        controller.append(word('b'), '')
        controller.append(word('c'), '')
        self.assertFalse(controller.at_newest())
        controller.go_forward_in_history()
        self.assertEqual(controller.current()[0].term, 'b')
        controller.go_forward_in_history()
        self.assertEqual(controller.current()[0].term, 'c')
        self.assertTrue(controller.at_newest())

    def test_previous_hit_returns_to_an_actual_previously_displayed_hit(self):
        controller = StudyModeController()
        controller.show_newest(word('a'), 'quote a')
        controller.show_newest(word('b'), 'quote b')
        controller.show_newest(word('c'), 'quote c')
        self.assertEqual(controller.go_previous()[0].term, 'b')
        self.assertEqual(controller.go_previous()[0].term, 'a')
        # already oldest: stays put, never fabricates or wraps around
        self.assertEqual(controller.go_previous()[0].term, 'a')

    def test_reset_clears_history(self):
        controller = StudyModeController()
        controller.show_newest(word('a'), '')
        controller.reset()
        self.assertIsNone(controller.current())
        self.assertTrue(controller.at_newest())

    def test_history_cap_does_not_grow_unbounded(self):
        controller = StudyModeController()
        for i in range(300):
            controller.show_newest(word(str(i)), '')
        self.assertLessEqual(len(controller.history), 200)
        self.assertEqual(controller.current()[0].term, '299')


if __name__ == '__main__':
    unittest.main()
