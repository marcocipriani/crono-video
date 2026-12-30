import unittest

from crono.timing import (av_offset, common_time, crossing_time, line_distance,
                          local_time, speed_of_sound)

LINE = ((100, 400), (100, 200))


class TimingTest(unittest.TestCase):
    def test_speed_of_sound(self):
        self.assertAlmostEqual(speed_of_sound(10), 337.36, places=2)

    def test_crossing_is_interpolated(self):
        self.assertAlmostEqual(crossing_time(1.0, (90, 300), 1.1, (130, 300), LINE), 1.025)

    def test_right_to_left_gives_same_result(self):
        self.assertAlmostEqual(crossing_time(1.0, (110, 300), 1.1, (70, 300), LINE), 1.025)

    def test_click_exactly_on_line(self):
        self.assertAlmostEqual(crossing_time(1.0, (90, 300), 1.1, (100, 300), LINE), 1.1)

    def test_tilted_line_uses_height_of_click(self):
        self.assertAlmostEqual(line_distance((110, 300), ((100, 400), (120, 200))), 0)

    def test_same_side_is_refused(self):
        with self.assertRaisesRegex(ValueError, "lati opposti"):
            crossing_time(1.0, (90, 300), 1.1, (95, 300), LINE)

    def test_clock_offset_and_sound_delay_cancel(self):
        # orologio di C avanti di 5 s, a 43,35 m, audio in ritardo di 20 ms
        w = 5 + 43.35 / speed_of_sound(10) + 0.020
        self.assertAlmostEqual(common_time(15.0, w, 0.020, 43.35, 10), 10.0)
        self.assertAlmostEqual(local_time(10.0, w, 0.020, 43.35, 10), 15.0)

    def test_av_offset_is_median_and_ignores_one_bad_click(self):
        contacts = [1.0, 2.0, 3.0, 4.0, 5.0]
        travel = 1 / speed_of_sound(10)
        onsets = [t + travel + 0.030 for t in contacts]
        onsets[2] += 0.4
        self.assertAlmostEqual(av_offset(contacts, onsets, 1, 10), 0.030)


if __name__ == "__main__":
    unittest.main()
