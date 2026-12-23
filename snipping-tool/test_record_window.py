#!/usr/bin/python3
"""The window in a recording is found by its edges, whatever is in it and whatever surrounds it."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent/'src'))
from record_window import window_area  # noqa: E402


def picture(solid, shadow=True, width=400, height=300, at=(40, 30, 241, 181), row=None):
    """A screen-sized picture with a window (201 x 151) at `at`, its shadow and the outline many themes draw in it."""
    row = row or width * 4
    data = bytearray(row * height)
    for y in range(height):
        for x in range(width):
            far = max(at[0] - x, x + 1 - at[2], at[1] - y, y + 1 - at[3])
            data[y * row + x * 4 + 3] = (solid if far <= 0 else 0 if not shadow or far > 24
                                         else 78 if far == 1 else 50 - far * 2)
    return bytes(data)


class WindowArea(unittest.TestCase):
    def test_solid_glass_and_clear_windows(self):
        for solid in (255, 140, 0):
            self.assertEqual(window_area(picture(solid), 400, 300), (40, 30, 160, 120), solid)

    def test_without_a_shadow_and_with_padded_rows(self):
        self.assertEqual(window_area(picture(255, shadow=False), 400, 300), (40, 30, 160, 120))
        self.assertEqual(window_area(picture(255, row=1664), 400, 300), (40, 30, 160, 120))

    def test_window_at_the_edge_of_the_screen(self):
        self.assertEqual(window_area(picture(255, at=(0, 0, 400, 300)), 400, 300), (0, 0, 0, 0))
        self.assertEqual(window_area(picture(255, at=(0, 0, 200, 300)), 400, 300), (0, 0, 200, 0))

    def test_nothing_to_find(self):
        self.assertIsNone(window_area(picture(0, shadow=False), 400, 300))
        self.assertIsNone(window_area(picture(255, at=(40, 30, 60, 50)), 400, 300))


if __name__ == '__main__':
    unittest.main()
