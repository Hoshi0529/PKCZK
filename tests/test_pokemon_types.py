from unittest import TestCase

from ui.pokemon_types import MAX_TOTAL_STAT_POINTS, stat_point_slider_max


class StatPointSliderMaxTest(TestCase):
    def test_limit_never_allows_the_total_to_exceed_66(self):
        self.assertEqual(MAX_TOTAL_STAT_POINTS, 66)
        self.assertEqual(stat_point_slider_max(current_points=10, other_points=55), 11)
        self.assertEqual(stat_point_slider_max(current_points=10, other_points=56), 10)

    def test_each_stat_is_capped_at_32(self):
        self.assertEqual(stat_point_slider_max(current_points=10, other_points=20), 32)

    def test_existing_over_limit_value_can_be_reduced(self):
        self.assertEqual(stat_point_slider_max(current_points=10, other_points=60), 10)
